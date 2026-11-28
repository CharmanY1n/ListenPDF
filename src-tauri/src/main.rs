#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde_json::{json, Value};
use std::{
    fs::{File, OpenOptions},
    io::{BufRead, BufReader, Write},
    path::PathBuf,
    process::{Child, ChildStdin, ChildStdout, Command, Stdio},
    sync::Mutex,
};
use tauri::Manager;

#[derive(Default)]
struct Backend(Mutex<Option<Engine>>);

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

        let bundled = app
            .path()
            .resource_dir()
            .map_err(|e| e.to_string())?
            .join("engine")
            .join("listenpdf-engine.exe");
        let mut command = if bundled.is_file() {
            Command::new(bundled)
        } else if cfg!(debug_assertions) {
            let source = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
            let interpreter = std::env::var_os("LISTENPDF_PYTHON")
                .map(PathBuf::from)
                .unwrap_or_else(|| source.join(".venv/Scripts/python.exe"));
            let mut python = Command::new(interpreter);
            python.arg(source.join("backend/main.py"));
            python
        } else {
            return Err("The ListenPDF engine is missing. Reinstall ListenPDF.".into());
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
        .manage(Backend::default())
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![library])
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
