use crate::pg_port::select_pg_port;
use rand::RngCore;
use serde::Serialize;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Serialize)]
pub struct LocalRuntimeInfo {
    pub api_base_url: String,
    pub local_admin_token: String,
    pub pg_port: u16,
    pub api_port: u16,
    pub data_dir: String,
    pub managed_pg_started: bool,
    pub managed_api_started: bool,
    pub status_note: String,
}

pub struct ProcessSupervisor {
    pub info: LocalRuntimeInfo,
    pg_bin_dir: Option<PathBuf>,
    pg_data_dir: PathBuf,
    api_child: Option<Child>,
}

fn pick_free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|listener| listener.local_addr())
        .map(|addr| addr.port())
        .unwrap_or(18000)
}

fn generate_local_admin_token() -> String {
    let mut bytes = [0u8; 32];
    rand::rngs::OsRng.fill_bytes(&mut bytes);
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn exe_path(dir: &Path, name: &str) -> PathBuf {
    #[cfg(target_os = "windows")]
    {
        dir.join(format!("{name}.exe"))
    }
    #[cfg(not(target_os = "windows"))]
    {
        dir.join(name)
    }
}

fn wait_for_tcp_ready(port: u16, child: &mut Child, timeout_secs: u64) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let deadline = Instant::now() + Duration::from_secs(timeout_secs);
    while Instant::now() < deadline {
        if let Ok(Some(_)) = child.try_wait() {
            return false;
        }
        if TcpStream::connect_timeout(&addr, Duration::from_millis(250)).is_ok() {
            return true;
        }
        thread::sleep(Duration::from_millis(200));
    }
    false
}

fn configure_portable_pg(pg_data_dir: &Path, port: u16) -> std::io::Result<()> {
    let conf_path = pg_data_dir.join("postgresql.conf");
    let mut file = OpenOptions::new().append(true).open(conf_path)?;
    writeln!(file, "\n# SuperWiki Desktop portable settings")?;
    writeln!(file, "listen_addresses = '127.0.0.1'")?;
    writeln!(file, "port = {port}")?;
    writeln!(file, "shared_buffers = '64MB'")?;
    // Disable Unix domain socket on POSIX to avoid macOS 103-byte path limit
    #[cfg(not(target_os = "windows"))]
    writeln!(file, "unix_socket_directories = ''")?;
    Ok(())
}

impl ProcessSupervisor {
    pub fn bootstrap(app_data_dir: PathBuf, signed_runtime: Option<PathBuf>) -> Self {
        let _ = fs::create_dir_all(&app_data_dir);
        let pg_data_dir = app_data_dir.join("pgdata");
        let storage_dir = app_data_dir.join("storage");
        let pg_log_file = app_data_dir.join("postgres.log");
        let _ = fs::create_dir_all(&storage_dir);

        let mut notes: Vec<String> = Vec::new();
        let pg_port = select_pg_port(&app_data_dir).unwrap_or_else(|err| {
            notes.push(format!("failed to persist PostgreSQL port: {err}"));
            pick_free_port()
        });
        let api_port = pick_free_port();
        let local_admin_token = generate_local_admin_token();

        let pg_bin_dir = std::env::var("SUPERWIKI_PG_BIN_DIR")
            .ok()
            .map(PathBuf::from)
            .filter(|p| p.is_dir());

        let mut managed_pg_started = false;
        let mut managed_api_started = false;

        // 1. Start managed local PostgreSQL if portable binaries are configured
        if let Some(ref bin_dir) = pg_bin_dir {
            let pg_ctl = exe_path(bin_dir, "pg_ctl");
            if !pg_data_dir.join("PG_VERSION").exists() {
                let init_ok = Command::new(&pg_ctl)
                    .args([
                        "init",
                        "-D",
                        &pg_data_dir.to_string_lossy(),
                        "-o",
                        "-U superwiki_local --auth=trust --encoding=UTF8 --no-locale",
                    ])
                    .stdin(Stdio::null())
                    .stdout(Stdio::null())
                    .stderr(Stdio::null())
                    .status()
                    .map(|s| s.success())
                    .unwrap_or(false);
                if init_ok {
                    let _ = configure_portable_pg(&pg_data_dir, pg_port);
                } else {
                    notes.push("pg_ctl init failed".to_string());
                }
            }

            // Important (Stage 0 lesson): never attach stdout/stderr pipes to pg_ctl start on Windows.
            // Apply the persisted port on every start, including existing database clusters.
            let pg_port_opt = format!("-p {pg_port}");
            let start_ok = Command::new(&pg_ctl)
                .args([
                    "-D",
                    &pg_data_dir.to_string_lossy(),
                    "-l",
                    &pg_log_file.to_string_lossy(),
                    "-o",
                    &pg_port_opt,
                    "-w",
                    "start",
                ])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status()
                .map(|s| s.success())
                .unwrap_or(false);

            if start_ok {
                managed_pg_started = true;
            } else {
                notes.push("pg_ctl start failed".to_string());
            }
        } else {
            notes
                .push("SUPERWIKI_PG_BIN_DIR not set; running in external backend mode".to_string());
        }

        // 2. Start managed local Python FastAPI + Worker if runtime path is configured
        let mut api_child: Option<Child> = None;
        if let Ok(python_bin) = std::env::var("SUPERWIKI_PYTHON_BIN") {
            let db_url =
                format!("postgresql+asyncpg://superwiki_local@127.0.0.1:{pg_port}/postgres");
            let mut command = Command::new(python_bin);
            if let Some(ref root) = signed_runtime {
                command
                    .env("SUPERWIKI_BUILD_ROOT", root)
                    .env("PYTHONPATH", root.join("services/core/src"));
            }
            match command
                .args([
                    "-m",
                    "superwiki_core.desktop_runner",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    &api_port.to_string(),
                ])
                .env("SUPERWIKI_RUNTIME_MODE", "desktop")
                .env("SUPERWIKI_LOCAL_ADMIN_TOKEN", &local_admin_token)
                .env("SUPERWIKI_DATABASE_URL", db_url)
                .env(
                    "SUPERWIKI_STORAGE_ROOT",
                    storage_dir.to_string_lossy().as_ref(),
                )
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
            {
                Ok(mut child) => {
                    if wait_for_tcp_ready(api_port, &mut child, 15) {
                        managed_api_started = true;
                    } else {
                        notes.push("Local Python API did not become ready within 15s".to_string());
                    }
                    api_child = Some(child);
                }
                Err(err) => notes.push(format!("failed to spawn python core: {err}")),
            }
        }

        let api_base_url = if managed_api_started {
            format!("http://127.0.0.1:{api_port}")
        } else {
            "http://127.0.0.1:8000".to_string()
        };

        let info = LocalRuntimeInfo {
            api_base_url,
            local_admin_token,
            pg_port,
            api_port,
            data_dir: app_data_dir.to_string_lossy().to_string(),
            managed_pg_started,
            managed_api_started,
            status_note: if notes.is_empty() {
                "managed_local_ready".to_string()
            } else {
                notes.join("; ")
            },
        };

        Self {
            info,
            pg_bin_dir,
            pg_data_dir,
            api_child,
        }
    }

    pub fn shutdown(&mut self) {
        if let Some(mut child) = self.api_child.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
        if let Some(ref bin_dir) = self.pg_bin_dir {
            let pg_ctl = exe_path(bin_dir, "pg_ctl");
            let _ = Command::new(pg_ctl)
                .args([
                    "-D",
                    &self.pg_data_dir.to_string_lossy(),
                    "-m",
                    "fast",
                    "stop",
                ])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status();
        }
    }
}
