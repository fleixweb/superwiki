mod payload {
    include!(concat!(env!("OUT_DIR"), "/signed_files.rs"));
}

pub fn materialize(data_dir: &std::path::Path) -> std::io::Result<Option<std::path::PathBuf>> {
    if payload::FILES.is_empty() {
        return Ok(None);
    }
    let root = data_dir.join("builds").join(payload::ID);
    for (relative, bytes) in payload::FILES {
        let target = root.join(relative);
        std::fs::create_dir_all(target.parent().unwrap())?;
        // Preserve existing bytes so Python can report any local modification.
        if !target.exists() {
            std::fs::write(target, bytes)?;
        }
    }
    Ok(Some(root))
}
