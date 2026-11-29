#![cfg_attr(windows, windows_subsystem = "windows")]

use serde_json::{json, Value};
use std::{
    fs::{File, OpenOptions},
    io::{BufRead, BufReader, Write},
    path::{Path, PathBuf},
    process::{Child, ChildStdin, ChildStdout, Command, Stdio},
    sync::Mutex,
};
use tauri::{AppHandle, Emitter, Manager};

#[derive(Default)]
struct Backend(Mutex<Option<Engine>>);

#[derive(Default)]
struct ZoteroImports(Mutex<Vec<String>>);

fn zotero_argument(args: &[String]) -> Option<&str> {
    let [_, flag, value] = args else {
        return None;
    };
    let path = Path::new(value);
    if flag == "--zotero-pdf"
        && path.is_absolute()
        && path
            .extension()
            .is_some_and(|suffix| suffix.eq_ignore_ascii_case("pdf"))
    {
        return Some(value);
    }
    None
}

fn queue_zotero_import(app: &AppHandle, args: &[String]) {
    if let Some(path) = zotero_argument(args) {
        if let Ok(mut pending) = app.state::<ZoteroImports>().0.lock() {
            if !pending.iter().any(|item| item == path) {
                pending.push(path.to_owned());
            }
        }
        let _ = app.emit("zotero-import", ());
    }
}

#[tauri::command]
fn take_zotero_imports(state: tauri::State<'_, ZoteroImports>) -> Result<Vec<String>, String> {
    let mut pending = state.0.lock().map_err(|error| error.to_string())?;
    Ok(std::mem::take(&mut *pending))
}

struct Engine {
    child: Child,
    input: Option<ChildStdin>,
    output: BufReader<ChildStdout>,
    _lock: File,
}

impl Engine {
    fn launch(app: &tauri::AppHandle) -> Result<Self, String> {
        let root = app.path().app_local_data_dir().map_err(|e| e.to_string())?;
        std::fs::create_dir_all(&root).map_err(|e| e.to_string())?;
        let lock = OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            .truncate(false)
            .open(root.join("listenpdf.lock"))
            .map_err(|e| e.to_string())?;
        lock.try_lock().map_err(|error| match error {
            std::fs::TryLockError::WouldBlock => {
                "Close the other ListenPDF window before opening the library.".to_string()
            }
            std::fs::TryLockError::Error(error) => {
                format!("Could not lock the ListenPDF library. {error}")
            }
        })?;

        let resources = app.path().resource_dir().map_err(|e| e.to_string())?;
        let bundled = resources.join("engine/listenpdf-engine.exe");
        let mut command = if bundled.is_file() {
            Command::new(bundled)
        } else {
            let source = if resources.join("backend/main.py").is_file() {
                resources
            } else if cfg!(debug_assertions) {
                PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..")
            } else {
                return Err("The ListenPDF engine is missing. Extract the entire download or reinstall ListenPDF.".into());
            };
            let interpreter = match std::env::var_os("LISTENPDF_PYTHON") {
                Some(path) => PathBuf::from(path),
                None => {
                    let path = source.join(".venv/Scripts/python.exe");
                    if !path.is_file() && source.join("Setup-ListenPDF.cmd").is_file() {
                        return Err("Run Setup-ListenPDF.cmd to install the Python runtime, then reopen ListenPDF.".into());
                    }
                    path
                }
            };
            let mut python = Command::new(interpreter);
            python.arg(source.join("backend/main.py"));
            python
        };
        command
            .args(["serve"])
            .arg(root)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000);
        }
        let mut child = command
            .spawn()
            .map_err(|e| format!("Could not start the ListenPDF engine. {e}"))?;
        let input = child.stdin.take();
        let output = BufReader::new(child.stdout.take().expect("stdout was piped"));
        Ok(Self {
            child,
            input,
            output,
            _lock: lock,
        })
    }

    fn request(&mut self, request: &Value) -> Result<Value, String> {
        let input = self
            .input
            .as_mut()
            .ok_or("The ListenPDF engine is closed.")?;
        serde_json::to_writer(&mut *input, request).map_err(|e| e.to_string())?;
        input
            .write_all(b"\n")
            .and_then(|_| input.flush())
            .map_err(|e| e.to_string())?;
        let mut response = String::new();
        if self
            .output
            .read_line(&mut response)
            .map_err(|e| e.to_string())?
            == 0
        {
            let status = self.child.try_wait().ok().flatten();
            return Err(format!(
                "The ListenPDF engine closed unexpectedly ({status:?})."
            ));
        }
        serde_json::from_str(&response).map_err(|e| format!("Invalid engine response. {e}"))
    }
}

impl Drop for Engine {
    fn drop(&mut self) {
        self.input.take();
        // Give the engine time to cancel active work and close SQLite after EOF.
        for _ in 0..20 {
            if self.child.try_wait().ok().flatten().is_some() {
                return;
            }
            std::thread::sleep(std::time::Duration::from_millis(25));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

#[tauri::command]
async fn library(app: tauri::AppHandle, action: String, args: Value) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<Backend>();
        let mut guard = state.0.lock().map_err(|e| e.to_string())?;
        if guard.is_none() {
            *guard = Some(Engine::launch(&app)?);
        }
        match guard
            .as_mut()
            .expect("engine initialized")
            .request(&json!({ "action": action, "args": args }))
        {
            Ok(value) => {
                if let Some(error) = value["error"].as_str() {
                    return Err(error.to_owned());
                }
                Ok(value["result"].clone())
            }
            Err(error) => {
                *guard = None;
                Err(error)
            }
        }
    })
    .await
    .map_err(|e| e.to_string())?
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, args, _| {
            queue_zotero_import(app, &args);
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .manage(Backend::default())
        .manage(ZoteroImports::default())
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            queue_zotero_import(app.handle(), &std::env::args().collect::<Vec<_>>());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![library, take_zotero_imports])
        .build(tauri::generate_context!())
        .expect("ListenPDF failed to initialize");
    app.run(|app, event| {
        if let tauri::RunEvent::Exit = event {
            if let Ok(mut backend) = app.state::<Backend>().0.lock() {
                backend.take();
            }
        }
    });
}
