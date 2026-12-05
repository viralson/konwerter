fn main() {
    // ikona i opis pliku .exe (widoczne w Eksploratorze)
    if std::env::var("CARGO_CFG_TARGET_OS").map(|v| v == "windows").unwrap_or(false) {
        let mut res = winresource::WindowsResource::new();
        res.set_icon("assets/konwerter.ico");
        res.set("FileDescription", "Konwerter Minecraft");
        res.set("ProductName", "Konwerter Minecraft");
        res.set("OriginalFilename", "Konwerter Minecraft.exe");
        if let Err(e) = res.compile() {
            println!("cargo:warning=nie udało się dodać ikony: {e}");
        }
    }
    println!("cargo:rerun-if-changed=assets/konwerter.ico");
}
