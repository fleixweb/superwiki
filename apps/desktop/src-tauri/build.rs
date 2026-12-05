fn main() {
    use std::hash::{Hash, Hasher};
    use std::{env, fs, path::Path};
    fn collect(root: &Path, directory: &Path, files: &mut Vec<(String, std::path::PathBuf)>) {
        for entry in fs::read_dir(directory).expect("read signed runtime") {
            let path = entry.expect("signed runtime entry").path();
            if path.file_name().is_some_and(|name| name == "__pycache__")
                || path.extension().is_some_and(|ext| ext == "pyc" || ext == "pyo")
            {
                continue;
            }
            if path.is_dir() {
                collect(root, &path, files);
            } else {
                let relative = path
                    .strip_prefix(root)
                    .unwrap()
                    .to_string_lossy()
                    .replace('\\', "/");
                files.push((relative, path));
            }
        }
    }
    println!("cargo:rerun-if-env-changed=SUPERWIKI_SIGNED_RUNTIME_ROOT");
    let mut files = Vec::new();
    if let Some(root) = env::var_os("SUPERWIKI_SIGNED_RUNTIME_ROOT") {
        let root = std::path::PathBuf::from(root);
        assert!(
            root.join("build-manifest.json").is_file(),
            "missing build manifest"
        );
        assert!(
            root.join("build-manifest.sig").is_file(),
            "missing build signature"
        );
        collect(&root, &root, &mut files);
    }
    files.sort_by(|a, b| a.0.cmp(&b.0));
    let mut hash = std::collections::hash_map::DefaultHasher::new();
    let mut generated = String::from("pub const FILES: &[(&str, &[u8])] = &[\n");
    for (relative, path) in files {
        println!("cargo:rerun-if-changed={}", path.display());
        relative.hash(&mut hash);
        fs::read(&path).expect("read embedded file").hash(&mut hash);
        generated.push_str(&format!(
            "({:?}, include_bytes!({:?})),\n",
            relative,
            path.to_string_lossy()
        ));
    }
    generated.push_str(&format!(
        "];\npub const ID: &str = {:?};\n",
        format!("{:016x}", hash.finish())
    ));
    fs::write(
        Path::new(&env::var_os("OUT_DIR").unwrap()).join("signed_files.rs"),
        generated,
    )
    .unwrap();
    tauri_build::build()
}
