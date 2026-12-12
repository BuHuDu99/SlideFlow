const NATIVE_HOST = "com.buihuuduc.slideflow";
const ECADEMY_ORIGIN = "https://hoitaimuihongnhi.ecademy.vn";
const CAPTIONS_MENU = "slideflow-captions";

function normalizeYouTubeTab(tab) {
  const source = new URL(tab.url || "");
  const hostname = source.hostname.toLowerCase();
  const allowedHosts = new Set([
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
  ]);
  if (!allowedHosts.has(hostname)) {
    throw new Error("Tab hiện tại không phải YouTube.");
  }

  let videoId = "";
  if (hostname === "youtu.be") {
    videoId = source.pathname.split("/").filter(Boolean)[0] || "";
  } else {
    videoId = source.searchParams.get("v") || "";
    if (!videoId && source.pathname.startsWith("/shorts/")) {
      videoId = source.pathname.split("/")[2] || "";
    }
  }
  if (/^[A-Za-z0-9_-]{11}$/.test(videoId)) {
    return {
      action: "enqueue",
      url: `https://www.youtube.com/watch?v=${videoId}`,
      title: (tab.title || "").replace(/\s+-\s+YouTube\s*$/, "").trim(),
    };
  }

  const playlistId = source.searchParams.get("list") || "";
  if (playlistId) {
    return {
      action: "playlist",
      url: `https://www.youtube.com/playlist?list=${encodeURIComponent(playlistId)}`,
      title: (tab.title || "").replace(/\s+-\s+YouTube\s*$/, "").trim(),
    };
  }
  throw new Error("Hãy mở một video hoặc playlist YouTube rồi thử lại.");
}

async function readEcademyTab(captions) {
  // Chrome serializes this function before running it in the tab.
  const origin = "https://hoitaimuihongnhi.ecademy.vn";
  if (location.origin !== origin || !/^\/trang-chu\/hoi-thao\/[0-9]+(?:\/|$)/.test(location.pathname)) {
    return { players: [], message: "Mở tab bản ghi Ecademy đang đăng nhập." };
  }
  const sourcePath = location.pathname;

  const youtubeHosts = new Set([
    "www.youtube.com", "youtube.com", "www.youtube-nocookie.com", "youtube-nocookie.com",
  ]);
  const players = new Map();
  const documents = [document];
  for (const doc of documents) {
    for (const frame of doc.querySelectorAll("iframe[src]")) {
      if (!frame.getClientRects().length || doc.defaultView.getComputedStyle(frame).visibility !== "visible") {
        continue;
      }

      if (!URL.canParse(frame.src, doc.baseURI)) continue;
      const source = new URL(frame.src, doc.baseURI);
      if (source.protocol !== "https:" || source.username || source.password) continue;
      let id;
      if (youtubeHosts.has(source.hostname)) {
        id = /^\/embed\/([A-Za-z0-9_-]{11})\/?$/.exec(source.pathname)?.[1];
      } else if (source.origin === origin) {
        if (source.pathname === "/assets/plugins/video/web.html" && source.searchParams.get("type") === "youtube") {
          id = source.searchParams.get("vid");
        }
        if (frame.contentDocument) documents.push(frame.contentDocument);
      }
      if (/^[A-Za-z0-9_-]{11}$/.test(id || "")) {
        players.set(id, { id, title: frame.title });
      }
    }
  }
  if (players.size || !captions) return { players: [...players.values()] };

  const videos = documents.flatMap(doc => [...doc.querySelectorAll("video")].filter(video =>
    video.getClientRects().length && doc.defaultView.getComputedStyle(video).visibility === "visible"
  ));
  const playing = videos.filter(video => !video.paused && !video.ended);
  const candidates = playing.length ? playing : videos;
  if (candidates.length !== 1) {
    return {players: [], message: "Mở hoặc phát bản ghi cần lấy phụ đề rồi thử lại."};
  }
  const video = candidates[0];
  const currentSource = video.currentSrc;
  const tracks = [...video.textTracks].filter(track => ["captions", "subtitles"].includes(track.kind));
  const track = tracks.find(item => item.mode === "showing")
    || tracks.find(item => /^vi(?:-|$)/i.test(item.language))
    || tracks.find(item => /^en(?:-|$)/i.test(item.language))
    || tracks[0];
  if (!track) return {players: [], message: "Trình phát Ecademy chưa cung cấp phụ đề."};

  let text;
  const mode = track.mode;
  try {
    if (mode === "disabled") track.mode = "hidden";
    const deadline = Date.now() + 6000;
    while (!track.cues?.length && video.isConnected && Date.now() < deadline) {
      await new Promise(resolve => setTimeout(resolve, 150));
    }
    const lines = [];
    for (const cue of track.cues || []) {
      const line = cue.getCueAsHTML?.()?.textContent?.replace(/\s+/g, " ").trim();
      if (line && lines.at(-1) !== line) lines.push(line);
    }
    text = lines.join("\n");
  } finally {
    if (mode === "disabled" && track.mode === "hidden") track.mode = mode;
  }
  if (sourcePath !== location.pathname || !video.isConnected || currentSource !== video.currentSrc) {
    return {players: [], message: "Trang bản ghi đã thay đổi. Hãy thử lại trên tab đang mở."};
  }
  if (!text) return {players: [], message: "Trình phát Ecademy chưa trả nội dung phụ đề."};

  const title = (video.title || document.title).replace(/[\\/:*?"<>|\x00-\x1f]+/g, " ").trim().slice(0, 55);
  const url = URL.createObjectURL(new Blob([text + "\n"], {type: "text/plain;charset=utf-8"}));
  const link = document.createElement("a");
  link.download = (title || "Video Ecademy") + " - phu de.txt";
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
  return {players: [], downloadStarted: true};
}

function showBadge(text, color, title) {
  chrome.action.setBadgeBackgroundColor({ color });
  chrome.action.setBadgeText({ text });
  chrome.action.setTitle({ title });
  setTimeout(() => {
    chrome.action.setBadgeText({ text: "" });
    chrome.action.setTitle({ title: "Gửi vào SlideFlow" });
  }, 4000);
}

async function sendTabToSlideFlow(tab, action = "enqueue") {
  let message;
  try {
    const source = new URL(tab.url || "");
    if (source.origin === ECADEMY_ORIGIN && /^\/trang-chu\/hoi-thao\/[0-9]+(?:\/|$)/.test(source.pathname)) {
      const [{ result = {} } = {}] = await chrome.scripting.executeScript({
        target: { tabId: tab.id },
        func: readEcademyTab,
        args: [action === "captions"],
      });
      if (result.downloadStarted) {
        showBadge("✓", "#2E7D32", "Đã gửi phụ đề. Kiểm tra mục Tải xuống của Chrome.");
        return;
      }
      const players = result.players || [];
      if (players.length !== 1) {
        throw new Error(players.length
          ? "Có nhiều trình phát. Mở video cần xử lý bằng nút Xem trên YouTube."
          : result.message || "Hãy mở nội dung và bấm Phát video YouTube trong hội thảo, rồi thử lại.");
      }
      message = normalizeYouTubeTab({
        url: "https://www.youtube.com/watch?v=" + players[0].id,
        title: players[0].title || tab.title,
      });
    } else {
      message = normalizeYouTubeTab(tab);
    }
    if (action === "captions") message.action = "captions";
  } catch (error) {
    showBadge("!", "#B3261E", error.message);
    return;
  }

  showBadge("…", "#D24726", "Đang gửi vào SlideFlow…");
  chrome.runtime.sendNativeMessage(NATIVE_HOST, message, (response) => {
    if (chrome.runtime.lastError) {
      showBadge("!", "#B3261E", chrome.runtime.lastError.message);
      return;
    }
    if (!response || !response.ok) {
      showBadge("!", "#B3261E", response?.error || "SlideFlow không phản hồi.");
      return;
    }
    showBadge("✓", "#2E7D32", response.message || "Đã gửi vào SlideFlow.");
  });
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: CAPTIONS_MENU,
    title: "Lấy phụ đề",
    contexts: ["action"],
  });
});
chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === CAPTIONS_MENU && tab) return sendTabToSlideFlow(tab, "captions");
});
chrome.action.onClicked.addListener(tab => sendTabToSlideFlow(tab));
