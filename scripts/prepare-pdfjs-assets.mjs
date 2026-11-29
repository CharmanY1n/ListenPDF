import { cpSync, mkdirSync } from 'node:fs';

const source = new URL('../node_modules/pdfjs-dist/', import.meta.url);
const destination = new URL('../public/pdfjs/', import.meta.url);
mkdirSync(destination, { recursive: true });
for (const directory of ['cmaps', 'standard_fonts']) {
  cpSync(new URL(directory, source), new URL(directory, destination), { recursive: true });
}
