use std::fs;
use std::io;
use std::net::TcpListener;
use std::path::Path;

const DEFAULT_PG_PORT: u16 = 54329;

pub fn select_pg_port(app_data_dir: &Path) -> io::Result<u16> {
    let port_file = app_data_dir.join("pg_port");
    let saved_port = fs::read_to_string(&port_file)
        .ok()
        .and_then(|value| value.trim().parse::<u16>().ok())
        .filter(|port| *port != 0);
    let preferred_port = saved_port.unwrap_or(DEFAULT_PG_PORT);
    let listener = TcpListener::bind(("127.0.0.1", preferred_port))
        .or_else(|_| TcpListener::bind(("127.0.0.1", DEFAULT_PG_PORT)))
        .or_else(|_| TcpListener::bind("127.0.0.1:0"))?;
    let actual_port = listener.local_addr()?.port();
    fs::write(port_file, format!("{actual_port}\n"))?;
    Ok(actual_port)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::net::TcpListener;
    use std::path::PathBuf;
    use std::sync::Mutex;
    use std::time::{SystemTime, UNIX_EPOCH};

    static PORT_TEST_LOCK: Mutex<()> = Mutex::new(());

    struct TestDirectory(PathBuf);

    impl TestDirectory {
        fn new() -> Self {
            let suffix = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos();
            let path = std::env::temp_dir()
                .join(format!("superwiki-port-{}-{suffix}", std::process::id()));
            fs::create_dir_all(&path).unwrap();
            Self(path)
        }
    }

    impl Drop for TestDirectory {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn first_start_uses_default_port_when_available() {
        let _guard = PORT_TEST_LOCK.lock().unwrap();
        let Ok(probe) = TcpListener::bind("127.0.0.1:54329") else {
            return;
        };
        drop(probe);
        let directory = TestDirectory::new();
        assert_eq!(select_pg_port(&directory.0).unwrap(), 54329);
        assert_eq!(
            fs::read_to_string(directory.0.join("pg_port"))
                .unwrap()
                .trim(),
            "54329"
        );
    }

    #[test]
    fn saved_fallback_port_survives_restarts() {
        let _guard = PORT_TEST_LOCK.lock().unwrap();
        let probe = TcpListener::bind("127.0.0.1:0").unwrap();
        let saved_port = probe.local_addr().unwrap().port();
        drop(probe);
        let directory = TestDirectory::new();
        fs::write(directory.0.join("pg_port"), saved_port.to_string()).unwrap();
        assert_eq!(select_pg_port(&directory.0).unwrap(), saved_port);
        assert_eq!(select_pg_port(&directory.0).unwrap(), saved_port);
    }

    #[test]
    fn occupied_ports_fall_back_and_persist_actual_port() {
        let _guard = PORT_TEST_LOCK.lock().unwrap();
        let _default_busy = TcpListener::bind("127.0.0.1:54329").ok();
        let saved_busy = TcpListener::bind("127.0.0.1:0").unwrap();
        let saved_port = saved_busy.local_addr().unwrap().port();
        let directory = TestDirectory::new();
        fs::write(directory.0.join("pg_port"), saved_port.to_string()).unwrap();
        let selected = select_pg_port(&directory.0).unwrap();
        assert_ne!(selected, 54329);
        assert_ne!(selected, saved_port);
        assert!(TcpListener::bind(("127.0.0.1", selected)).is_ok());
        assert_eq!(
            fs::read_to_string(directory.0.join("pg_port"))
                .unwrap()
                .trim(),
            selected.to_string()
        );
        assert_eq!(select_pg_port(&directory.0).unwrap(), selected);
    }

    #[test]
    fn invalid_saved_port_is_replaced_with_usable_port() {
        let _guard = PORT_TEST_LOCK.lock().unwrap();
        let directory = TestDirectory::new();
        for invalid in ["0", "not-a-port", "99999"] {
            fs::write(directory.0.join("pg_port"), invalid).unwrap();
            let selected = select_pg_port(&directory.0).unwrap();
            assert_ne!(selected, 0);
            assert!(TcpListener::bind(("127.0.0.1", selected)).is_ok());
        }
    }
}
