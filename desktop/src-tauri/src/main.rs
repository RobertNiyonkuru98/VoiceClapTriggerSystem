// No console window behind the app in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    tauri::Builder::default()
        // Replaces window.Notification with Windows notifications.
        .plugin(tauri_plugin_notification::init())
        // Opens target="_blank" links (map directions) in the default browser.
        .plugin(tauri_plugin_opener::init())
        .run(tauri::generate_context!())
        .expect("error while running MTEAS");
}
