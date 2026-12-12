import { spawnSync } from "node:child_process";
import { lstatSync } from "node:fs";
import { win32 } from "node:path";

const absoluteExe = (path: unknown): path is string => typeof path === "string" &&
  /^(?:[a-z]:[\\/]|\\\\)/i.test(path) && /\.exe$/i.test(path) && !/[\\/]WindowsApps[\\/]/i.test(path);

function installedPython() {
  const exe = win32.join(process.env.SystemRoot || "C:\\Windows", "System32", "WindowsPowerShell", "v1.0", "powershell.exe");
  const result = spawnSync(exe, ["-NoProfile", "-NonInteractive", "-Command",
    '[Console]::OutputEncoding=[Text.Encoding]::UTF8; [Environment]::GetEnvironmentVariable("SVAIB_PYTHON","User")'],
    { encoding: "utf8", timeout: 4000, maxBuffer: 4096, windowsHide: true });
  return result.status === 0 ? result.stdout.trim() : undefined;
}

// Never look in a project directory or use a .cmd shim for native Node spawn.
// Probes return the real interpreter, including when the entry point was py.exe.
export function findWindowsPython(env: NodeJS.ProcessEnv, saved: unknown, probe: (exe: string, args: string[]) => unknown, cwd = process.cwd()) {
  const path = Object.entries(env).find(([key]) => key.toUpperCase() === "PATH")?.[1] || "";
  const directories = path.split(";").map(entry => entry.trim().replace(/^"|"$/g, ""))
    .filter(entry => /^(?:[a-z]:[\\/]|\\\\)/i.test(entry) && win32.relative(cwd, entry) !== "");
  const entries: Array<[unknown, string[]]> = [[saved, []]];
  for (const name of ["python3.exe", "python.exe", "py.exe"]) {
    for (const directory of directories) entries.push([win32.join(directory, name), name === "py.exe" ? ["-3"] : []]);
  }
  const seen = new Set<string>();
  for (const [entry, args] of entries) {
    if (!absoluteExe(entry) || seen.has(entry.toLowerCase())) continue;
    seen.add(entry.toLowerCase());
    const executable = probe(entry, args);
    if (absoluteExe(executable)) return executable;
  }
}

let cached: string | undefined;
export function resetPythonRuntime() { cached = undefined; }
export function pythonRuntime() {
  if (process.platform !== "win32") return "python3";
  cached ??= findWindowsPython(process.env, installedPython(), (exe, args) => {
    try { if (!lstatSync(exe).isFile()) return; } catch { return; }
    const result = spawnSync(exe, [...args, "-I", "-B", "-c",
      "import json,sys; assert sys.version_info >= (3,10); print(json.dumps(sys.executable))"],
    { encoding: "utf8", timeout: 2000, maxBuffer: 4096, windowsHide: true });
    if (result.status === 0) try { return JSON.parse(result.stdout); } catch { /* Not Python. */ }
  });
  if (!cached) throw new Error("svaib: Pi не нашёл рабочий Python 3.10+. Запусти «Подготовка компьютера» и повтори проверку.");
  return cached;
}

// Never put an unfiltered traceback or the hook's input into Pi's model-visible error.
export function pythonFailureHint(stderr: string) {
  if (/python was not found|microsoft store/i.test(stderr)) return " — выбрана заглушка Python для Microsoft Store";
  if (/can't open file/i.test(stderr)) return " — Python не смог открыть файл хука";
  const missing = /ModuleNotFoundError: No module named '([\w.]{1,80})'/.exec(stderr);
  if (missing) return ` — отсутствует модуль ${missing[1]}`;
  if (/permissionerror|access is denied/i.test(stderr)) return " — нет доступа к файлу";
  return "";
}
