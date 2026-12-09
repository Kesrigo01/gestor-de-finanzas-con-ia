// Genera (o comprueba) src/api/esquema.gen.ts desde el OpenAPI de FastAPI.
//   node scripts/tipos.mjs            escribe el archivo
//   node scripts/tipos.mjs --comprobar falla si el archivo versionado difiere del generado
// Requiere Python con las dependencias del proyecto (PYTHON, o ../.venv/bin/python, o python3).
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const aqui = dirname(fileURLToPath(import.meta.url));
const interfaz = resolve(aqui, '..');
const raiz = resolve(interfaz, '..');
const destino = join(interfaz, 'src/api/esquema.gen.ts');
const comprobar = process.argv.includes('--comprobar');

const candidatos = [process.env.PYTHON, join(raiz, '.venv/bin/python'), 'python3'].filter(Boolean);
const python = candidatos.find((c) => !c.includes('/') || existsSync(c));

const tmp = mkdtempSync(join(tmpdir(), 'openapi-'));
try {
  const json = join(tmp, 'openapi.json');
  const salida = join(tmp, 'esquema.gen.ts');
  const py = spawnSync(python, [join(raiz, 'scripts/exportar_openapi.py'), json], { cwd: raiz, encoding: 'utf8', env: { ...process.env, PYTHONPATH: raiz } });
  if (py.status !== 0) {
    console.error(`No se pudo exportar el esquema OpenAPI (${python}). Defina PYTHON con un intérprete que tenga las dependencias del proyecto.\n${py.stderr}`);
    process.exit(2);
  }
  const bin = join(interfaz, 'node_modules/.bin/openapi-typescript');
  const ts = spawnSync(bin, [json, '-o', salida], { cwd: interfaz, encoding: 'utf8' });
  if (ts.status !== 0) {
    console.error(`openapi-typescript falló:\n${ts.stdout}${ts.stderr}`);
    process.exit(2);
  }
  const nuevo = readFileSync(salida, 'utf8');
  if (comprobar) {
    const actual = existsSync(destino) ? readFileSync(destino, 'utf8') : '';
    if (actual !== nuevo) {
      console.error('src/api/esquema.gen.ts no coincide con la API. Ejecute `pnpm run tipos` y revise el cambio.');
      process.exit(1);
    }
    console.log('esquema.gen.ts al día.');
  } else {
    writeFileSync(destino, nuevo);
    console.log('esquema.gen.ts escrito.');
  }
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
