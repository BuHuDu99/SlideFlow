import base64
import hashlib
import json
import plistlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXTENSION_ID = "lgebdjdlladiamggnnnebcjccadfbcfa"


class ChromeExtensionTests(unittest.TestCase):
    def test_manifest_has_stable_expected_extension_id(self):
        manifest_path = ROOT / "chrome_extension" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        public_key = base64.b64decode(manifest["key"])
        digest = hashlib.sha256(public_key).digest()[:16]
        computed_id = "".join(
            chr(ord("a") + nibble)
            for byte in digest
            for nibble in (byte >> 4, byte & 0xF)
        )

        self.assertEqual(EXTENSION_ID, computed_id)
        self.assertEqual(["activeTab", "nativeMessaging", "scripting", "contextMenus"], manifest["permissions"])
        self.assertNotIn("host_permissions", manifest)
        self.assertEqual("background.js", manifest["background"]["service_worker"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to run the extension script")
    def test_sends_only_the_canonical_youtube_link_from_the_ecademy_tab(self):
        subprocess.run(
            ["node", "-", str(ROOT / "chrome_extension" / "background.js")],
            input=r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const base = "https://hoitaimuihongnhi.ecademy.vn";
const location = new URL(base + "/trang-chu/hoi-thao/1333/noi-dung/1?code=private-fixture");
const frame = (src, title, contentDocument, visible = true) => ({
  src, title, contentDocument, getClientRects: () => visible ? [{}] : [],
});
const doc = (...frames) => ({
  baseURI: base,
  querySelectorAll: () => frames,
  defaultView: { getComputedStyle: () => ({visibility: "visible"}) },
});
const id = "Ab_Cd-Ef123";
const youtube = frame("https://www.youtube-nocookie.com/embed/" + id + "?origin=private-fixture", "Bài giảng");
const wrapper = frame(base + "/assets/plugins/video/web.html?vid=" + id + "&type=youtube", "Wrapper", doc(youtube));
const hidden = frame("https://www.youtube.com/embed/Hidd_en0000", "Hidden", null, false);
const spoof = frame("https://www.youtube.com.attacker.test/embed/Spoof_ed000", "Spoof");
const sent = [];
const sandbox = {URL, Blob, location, document: doc(wrapper, hidden, spoof), setTimeout: () => 0};
let onClick;
let onMenu;
sandbox.chrome = {
  action: {
    onClicked: {addListener: handler => { onClick = handler; }},
    setBadgeBackgroundColor() {}, setBadgeText() {}, setTitle() {},
  },
  contextMenus: {
    create: item => assert.equal(item.title, "Lấy phụ đề"),
    onClicked: {addListener: handler => { onMenu = handler; }},
  },
  scripting: {
    executeScript: async request => {
      assert.deepEqual({ ...request.target }, {tabId: 1});
      return [{result: await request.func(...request.args)}];
    },
  },
  runtime: {
    onInstalled: {addListener: handler => handler()},
    sendNativeMessage: (host, message, reply) => {
      assert.equal(host, "com.buihuuduc.slideflow");
      sent.push(JSON.stringify(message));
      reply({ok: true});
    },
  },
};
vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), sandbox);
(async () => {
  await onClick({id: 1, url: location.href, title: "Hội thảo 1333"});
  assert.deepEqual(sent.map(JSON.parse), [{action: "enqueue", url: "https://www.youtube.com/watch?v=" + id, title: "Bài giảng"}]);
  sandbox.document = doc(youtube, frame("https://www.youtube.com/embed/Another0001", "Another"));
  await onClick({id: 1, url: location.href, title: "Hội thảo 1333"});
  assert.equal(sent.length, 1, "the extension should not choose between two visible videos");
  await onClick({id: 1, url: "https://www.youtube.com/watch?v=" + id, title: "Video - YouTube"});
  assert.equal(JSON.parse(sent[1]).title, "Video");
  sandbox.document = doc(youtube);
  await onMenu({menuItemId: "slideflow-captions"}, {id: 1, url: location.href, title: "Hội thảo 1333"});
  assert.deepEqual(JSON.parse(sent[2]), {action: "captions", url: "https://www.youtube.com/watch?v=" + id, title: "Bài giảng"});

  const track = {language: "vi", kind: "subtitles", mode: "disabled", cues: [
    {getCueAsHTML: () => ({textContent: "Phụ đề trong phiên hiện tại"})}
  ]};
  const video = {title: "Bản ghi thử", textTracks: [track], isConnected: true, getClientRects: () => [{}]};
  const anchor = {click() { this.clicked = true; }};
  sandbox.document = {
    ...doc(),
    querySelectorAll: selector => selector === "video" ? [video] : [],
    createElement: name => name === "a" ? anchor : null,
  };
  await onMenu({menuItemId: "slideflow-captions"}, {id: 1, url: location.href});
  assert.equal(sent.length, 3, "native captions should be saved without a desktop request");
  assert.equal(track.mode, "disabled");
  assert.equal(anchor.download, "Bản ghi thử - phu de.txt");
  assert.equal(anchor.clicked, true);
  assert.equal(await (await fetch(anchor.href)).text(), "Phụ đề trong phiên hiện tại\n");
  URL.revokeObjectURL(anchor.href);
})().catch(error => { console.error(error); process.exitCode = 1; });
""",
            text=True,
            capture_output=True,
            check=True,
        )

    def test_installer_allows_only_the_bundled_extension(self):
        installer = ROOT / "chrome_extension" / "install_host.command"
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            app_path = root / "SlideFlow.app"
            host_path = app_path / "Contents" / "MacOS" / "SlideFlowChromeHost"
            host_path.parent.mkdir(parents=True)
            main_path = host_path.with_name("SlideFlow")
            shutil.copyfile("/usr/bin/true", main_path)
            main_path.chmod(0o755)
            shutil.copyfile("/usr/bin/true", host_path)
            host_path.chmod(0o755)
            with (app_path / "Contents" / "Info.plist").open("wb") as plist_file:
                plistlib.dump(
                    {
                        "CFBundleIdentifier": "com.buihuuduc.slideflow",
                        "CFBundleExecutable": "SlideFlow",
                        "CFBundlePackageType": "APPL",
                    },
                    plist_file,
                )
            subprocess.run(
                ["/usr/bin/codesign", "--force", "--sign", "-", str(host_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["/usr/bin/codesign", "--force", "--deep", "--sign", "-", str(app_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            manifest_directory = root / "NativeMessagingHosts"
            bridge_directory = root / "ChromeBridge"
            extension_directory = root / "ChromeExtension"
            environment = {
                "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                "SLIDEFLOW_NATIVE_HOST_DIR": str(manifest_directory),
                "SLIDEFLOW_BRIDGE_DIR": str(bridge_directory),
                "SLIDEFLOW_EXTENSION_INSTALL_DIR": str(extension_directory),
                "SLIDEFLOW_NONINTERACTIVE": "1",
            }

            install_result = subprocess.run(
                ["/bin/zsh", str(installer), str(app_path)],
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )
            self.assertEqual(
                0,
                install_result.returncode,
                install_result.stdout + install_result.stderr,
            )
            manifest_path = manifest_directory / "com.buihuuduc.slideflow.json"
            native_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            installed_host = bridge_directory / "SlideFlowChromeHost"
            installed_app_path = (
                bridge_directory / "slideflow-app-path.txt"
            ).read_text(encoding="utf-8").strip()
            installed_extension_manifest = json.loads(
                (extension_directory / "manifest.json").read_text(encoding="utf-8")
            )
            installed_background_exists = (extension_directory / "background.js").is_file()
            installed_icon_exists = (extension_directory / "icons" / "icon128.png").is_file()

        self.assertEqual(str(installed_host), native_manifest["path"])
        self.assertEqual(str(app_path.resolve()), installed_app_path)
        self.assertEqual(
            [f"chrome-extension://{EXTENSION_ID}/"],
            native_manifest["allowed_origins"],
        )
        self.assertEqual("SlideFlow — Gửi video", installed_extension_manifest["name"])
        self.assertTrue(installed_background_exists)
        self.assertTrue(installed_icon_exists)


if __name__ == "__main__":
    unittest.main()
