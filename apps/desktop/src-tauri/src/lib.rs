mod pg_port;
mod signed_runtime;
mod supervisor;

use std::sync::Mutex;
use supervisor::{LocalRuntimeInfo, ProcessSupervisor};
use tauri::{Manager, RunEvent, State};

struct AppSupervisorState(Mutex<ProcessSupervisor>);

#[tauri::command]
fn get_local_runtime_info(state: State<'_, AppSupervisorState>) -> LocalRuntimeInfo {
    state
        .0
        .lock()
        .expect("supervisor lock poisoned")
        .info
        .clone()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let data_dir = app
                .path()
                .app_data_dir()
                .unwrap_or_else(|_| std::env::temp_dir().join("superwiki-desktop"));
            let signed_runtime = signed_runtime::materialize(&data_dir)?;
            let sup = ProcessSupervisor::bootstrap(data_dir, signed_runtime);
            app.manage(AppSupervisorState(Mutex::new(sup)));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![get_local_runtime_info])
        .build(tauri::generate_context!())
        .expect("error while building SuperWiki desktop application");

    app.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            if let Some(state) = app_handle.try_state::<AppSupervisorState>() {
                if let Ok(mut sup) = state.0.lock() {
                    sup.shutdown();
                }
            }
        }
    });
}
