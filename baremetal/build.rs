// SPDX-License-Identifier: MIT
#[cfg(feature = "full-pico-lcd")]
mod bayer_tables;

// The runtime feedback sessions consume exactly these three subtrees. Keep
// the full pinned calibration on the build host and preserve their JSON paths.
#[cfg(feature = "isp-3a-test")]
fn camera_profile(root: &std::path::Path) {
    use serde_json::{json, Value};
    const SCENE: &str = "/main_scene/0/sub_scene/0/scene_isp32";
    let source = root.join(".tools/sc3336-iq.json");
    println!("cargo:rerun-if-changed={}", source.display());
    let profile: Value = serde_json::from_slice(&std::fs::read(source).unwrap()).unwrap();
    let scene = profile.pointer(SCENE).expect("missing ISP32 scene");
    let selected = json!({
        "sensor_calib": profile["sensor_calib"],
        "main_scene": [{"sub_scene": [{"scene_isp32": {
            "ae_calib": scene["ae_calib"],
            "wb_v32": scene["wb_v32"],
        }}]}],
    });
    let bytes = serde_json::to_vec(&selected).unwrap();
    // Fail the build on missing inputs or any numeric round-trip change.
    let check: Value = serde_json::from_slice(&bytes).unwrap();
    assert!(check["sensor_calib"].is_object());
    for key in ["ae_calib", "wb_v32"] {
        assert!(check.pointer(SCENE).unwrap()[key].is_object());
    }
    assert!(check == selected, "camera calibration changed while serializing");
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    #[cfg(feature = "full-pico-lcd")]
    {
        println!("cargo:rerun-if-changed=bayer_tables.rs");
        println!("cargo:rerun-if-changed=src/isp_replay_data.rs");
        bayer_tables::generate(scene, &out);
    }
    std::fs::write(out.join("feedback.json"), bytes).unwrap();
}

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    let root = std::path::PathBuf::from(std::env::var_os("CARGO_MANIFEST_DIR").unwrap());
    #[cfg(feature = "isp-3a-test")]
    camera_profile(&root);
    let ui = std::env::var_os("CARGO_FEATURE_NATIVE_UI").is_some();
    let script = if ui {"link-ui.ld"} else {"link.ld"};
    println!("cargo:rustc-link-arg=-T{}", root.join(script).display());
    println!("cargo:rerun-if-changed={}",script);
    if ui {
        // GNU bare-metal EHABI type tables use relative TARGET2 relocations.
        // LLD defaults to Linux GOT-relative, incompatible with this libgcc.
        println!("cargo:rustc-link-arg=--target2=rel");
        let tools=root.join(".tools/arm-gnu-toolchain-14.3.rel1-darwin-arm64-arm-none-eabi/bin/arm-none-eabi-g++");
        println!("cargo:rustc-link-search=native={}",root.join("build/ui").display());
        println!("cargo:rustc-link-lib=static=signerui");
        println!("cargo:rerun-if-changed=build/ui/libsignerui.a");
        println!("cargo:rustc-link-search=native={}",root.join("build/qr").display());
        println!("cargo:rustc-link-lib=static=signerqr");
        println!("cargo:rerun-if-changed=build/qr/libsignerqr.a");
        println!("cargo:rustc-link-search=native={}",root.join("build/regex").display());
        println!("cargo:rustc-link-lib=static=signerregex");
        println!("cargo:rerun-if-changed=build/regex/libsignerregex.a");
        println!("cargo:rustc-link-search=native={}",root.join("build/secp").display());
        println!("cargo:rustc-link-lib=static=signersecp");
        println!("cargo:rerun-if-changed=build/secp/libsignersecp.a");
        for name in ["stdc++", "m", "c", "gcc"] {
            let output=std::process::Command::new(&tools).args(["-mthumb","-mcpu=cortex-a7","-mfloat-abi=soft",&format!("-print-file-name=lib{}.a",name)]).output().expect("Run baremetal:cxx:setup");
            assert!(output.status.success());
            let path=std::path::PathBuf::from(String::from_utf8(output.stdout).unwrap().trim());
            assert!(path.is_file(),"Missing runtime {}",name);
            println!("cargo:rustc-link-search=native={}",path.parent().unwrap().display());
            println!("cargo:rustc-link-lib=static={}",name);
        }
    }
    if std::env::var_os("CARGO_FEATURE_RUNTIME_REPL").is_some() {
        let root = std::path::PathBuf::from(std::env::var_os("CARGO_MANIFEST_DIR").unwrap());
        let path = if ui && std::env::var_os("CARGO_FEATURE_FULL_PICO_LCD").is_some() {
            "build/micropython-full-ui"
        } else if ui {
            "build/micropython-ui"
        } else if std::env::var_os("CARGO_FEATURE_FULL_PICO_LCD").is_some() {
            "build/micropython-full-pico"
        } else if std::env::var_os("CARGO_FEATURE_RUNTIME_BOARD").is_some() {
            "build/micropython-board"
        } else {
            "build/micropython"
        };
        println!(
            "cargo:rustc-link-search=native={}",
            root.join(path).display()
        );
        println!("cargo:rustc-link-lib=static=micropython");
        println!("cargo:rerun-if-changed={}/libmicropython.a", path);
    }
}
