/**
 * Link -> MP3 frontend
 * Talks to the local backend (server.py).
 * - /api/info  : fetch title/thumbnail for a URL
 * - /api/download : convert & download mp3
 */

(function () {
  const urlInput = document.getElementById('urlInput');
  const nameInput = document.getElementById('nameInput');
  const fetchBtn = document.getElementById('fetchBtn');
  const convertBtn = document.getElementById('convertBtn');
  const statusText = document.getElementById('statusText');
  const metaTitle = document.getElementById('metaTitle');
  const metaSub = document.getElementById('metaSub');
  const metaThumb = document.getElementById('metaThumb');
  const thumbImg = document.getElementById('thumbImg');
  const progressWrap = document.getElementById('progressWrap');
  const progressFill = document.getElementById('progressFill');
  const badgeDot = document.getElementById('badgeDot');
  const badgeText = document.getElementById('badgeText');

  // When opened as a static file, default to localhost server.
  const API_BASE = (function () {
    const origin = window.location.origin;
    if (origin && origin !== 'null' && !origin.startsWith('file:')) return origin;
    return 'http://127.0.0.1:5000';
  })();

  let currentInfo = null;

  function setStatus(msg, type) {
    statusText.textContent = msg;
    statusText.className = 'status' + (type ? ' ' + type : '');
    const bar = document.getElementById('statusbarText');
    const dot = document.getElementById('statusDot');
    if (bar) bar.textContent = msg;
    if (dot) {
      dot.style.background = type === 'error' ? '#d06a55' : (type === 'ok' ? '#3a9a6d' : '#3a9a6d');
      dot.style.boxShadow = type === 'error' ? '0 0 0 4px rgba(208,106,85,.12)' : '0 0 0 4px rgba(58,154,109,.12)';
    }
  }

  const saveDirInput = document.getElementById('saveDirInput');
  const progressLabel = document.getElementById('progressLabel');
  const progressPct = document.getElementById('progressPct');
  const progressSpeed = document.getElementById('progressSpeed');
  const progressEta = document.getElementById('progressEta');
  const progressSize = document.getElementById('progressSize');

  function setBusy(busy) {
    fetchBtn.disabled = busy;
    convertBtn.disabled = busy;
    urlInput.disabled = busy;
    nameInput.disabled = busy;
    saveDirInput.disabled = busy;
    progressWrap.classList.toggle('show', busy);
    progressWrap.setAttribute('aria-hidden', busy ? 'false' : 'true');
    if (!busy) {
      progressFill.style.width = '0%';
      progressWrap.classList.remove('indeterminate');
    }
  }

  function setProgress(data) {
    const pct = Math.max(0, Math.min(100, Number(data.percent || 0)));
    progressFill.style.width = pct.toFixed(1) + '%';
    progressPct.textContent = pct.toFixed(0) + '%';
    progressLabel.textContent = data.status_text || data.phase || 'Working...';
    progressSpeed.textContent = 'Speed: ' + (data.speed || '—');
    progressEta.textContent = 'ETA: ' + (data.eta || '—');
    const sizeBits = [];
    if (data.total_text) sizeBits.push(data.total_text);
    if (data.size_text) sizeBits.push(data.size_text);
    progressSize.textContent = 'Size: ' + (sizeBits[0] || '—');
    if (data.status === 'done') {
      progressFill.style.width = '100%';
      progressPct.textContent = '100%';
    }
  }

  function sanitizeName(name) {
    return (name || '')
      .replace(/[<>:"/\\|?*\x00-\x1f]/g, '')
      .replace(/\s+/g, ' ')
      .trim()
      .replace(/[. ]+$/g, '')
      .slice(0, 180);
  }

  function isSupportedLink(url) {
    try {
      const u = new URL(url);
      const h = u.hostname.toLowerCase().replace(/^www\./, '');
      return (
        h === 'youtube.com' ||
        h === 'm.youtube.com' ||
        h === 'music.youtube.com' ||
        h === 'youtu.be' ||
        h === 'open.spotify.com'
      );
    } catch (e) {
      return false;
    }
  }

  function detectSource(url) {
    try {
      const h = new URL(url).hostname.toLowerCase();
      if (h.includes('spotify.com')) return 'Spotify';
      if (h.includes('music.youtube.com')) return 'YouTube Music';
      if (h.includes('youtu')) return 'YouTube';
      return 'Link';
    } catch (e) {
      return 'Link';
    }
  }

  function showThumb(url) {
    if (url) {
      thumbImg.src = url;
      thumbImg.onload = function () { metaThumb.classList.add('has-image'); };
      thumbImg.onerror = function () { metaThumb.classList.remove('has-image'); };
    } else {
      thumbImg.removeAttribute('src');
      metaThumb.classList.remove('has-image');
    }
  }

  function setMeta(info) {
    currentInfo = info;
    if (!info) {
      metaTitle.textContent = 'Nothing fetched yet';
      metaSub.textContent = 'Paste a link and hit “Fetch title”.';
      showThumb(null);
      return;
    }
    metaTitle.textContent = info.title || 'Unknown title';
    const bits = [];
    if (info.artist) bits.push(info.artist);
    if (info.source) bits.push(info.source);
    if (info.duration_text) bits.push(info.duration_text);
    metaSub.textContent = bits.join(' · ') || 'Ready to convert.';
    showThumb(info.thumbnail || null);
  }

  async function checkServer() {
    try {
      const res = await fetch(API_BASE + '/api/health', { method: 'GET' });
      if (!res.ok) throw new Error('bad status');
      const data = await res.json();
      badgeDot.className = 'badge-dot ok';
      badgeText.textContent = 'server connected';
      return data;
    } catch (e) {
      badgeDot.className = 'badge-dot err';
      badgeText.textContent = 'server offline (run server.py)';
      return null;
    }
  }

  async function fetchInfo() {
    const url = urlInput.value.trim();
    if (!url) {
      setStatus('Paste a YouTube or Spotify link first.', 'error');
      urlInput.focus();
      return;
    }
    if (!isSupportedLink(url)) {
      setStatus('That does not look like a supported YouTube/Spotify link.', 'error');
      return;
    }

    setBusy(true);
    setStatus('Fetching track info…');
    try {
      const res = await fetch(API_BASE + '/api/info?url=' + encodeURIComponent(url));
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.error || 'Could not fetch info.');
      }
      const info = {
        title: data.title || '',
        artist: data.artist || '',
        thumbnail: data.thumbnail || '',
        duration_text: data.duration_text || '',
        source: data.source || detectSource(url),
        id: data.id || null,
        webpage_url: data.webpage_url || url
      };
      setMeta(info);

      // Prefill name if empty or if it still matches previous auto-name.
      const currentName = nameInput.value.trim();
      const prevAuto = nameInput.dataset.autoname || '';
      if (!currentName || currentName === prevAuto) {
        const suggested = sanitizeName(info.title || 'track');
        nameInput.value = suggested;
        nameInput.dataset.autoname = suggested;
      }

      setStatus('Track info loaded. You can rename it before downloading.', 'ok');
    } catch (e) {
      setMeta(null);
      setStatus(e.message || 'Failed to fetch track info.', 'error');
    } finally {
      setBusy(false);
    }
  }

  function downloadBlob(blob, filename) {
    const a = document.createElement('a');
    const href = URL.createObjectURL(blob);
    a.href = href;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    // Keep the blob URL alive long enough for Safari (macOS) to start reading large files.
    setTimeout(() => URL.revokeObjectURL(href), 60000);
  }

  async function startJobWithRetry(payload) {
    const delays = [3000, 5000];
    for (let attempt = 0; attempt <= delays.length; attempt++) {
      let res;
      try {
        res = await fetch(API_BASE + '/api/jobs/start', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
      } catch (e) {
        throw new Error('Cannot reach the Link2MP3 server. Make sure the app is still running, then reload the page.');
      }
      // Free-hosted instances may return 502/503/504 while waking up.
      if ((res.status === 502 || res.status === 503 || res.status === 504) && attempt < delays.length) {
        setStatus('Server is waking up, retrying...', 'ok');
        await new Promise(r => setTimeout(r, delays[attempt]));
        continue;
      }
      return res;
    }
    return null;
  }

  // Fallback for older installed servers that predate /api/jobs/start.
  async function legacyDownload(url, safeName) {
    setStatus('Using compatibility mode...', 'ok');
    const res = await fetch(API_BASE + '/api/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: url, filename: safeName })
    });
    if (!res.ok) {
      const d = await res.json().catch(() => ({}));
      throw new Error(d.error || `Download failed (HTTP ${res.status}).`);
    }
    const blob = await res.blob();
    if (!blob || blob.size === 0) throw new Error('Server returned an empty file.');
    const finalName = filenameFromDisposition(res.headers.get('Content-Disposition'), safeName + '.mp3');
    downloadBlob(blob, finalName);
    setStatus('Downloaded: ' + finalName, 'ok');
  }

  function filenameFromDisposition(disposition, fallback) {
    if (!disposition) return fallback;
    // RFC 5987 filename*=UTF-8''...
    const star = disposition.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
    if (star && star[1]) {
      try { return decodeURIComponent(star[1]); } catch (e) { return star[1]; }
    }
    const plain = disposition.match(/filename\s*=\s*"?([^";]+)"?/i);
    if (plain && plain[1]) return plain[1];
    return fallback;
  }

  async function convertAndDownload() {
    const url = urlInput.value.trim();
    if (!url) {
      setStatus('Paste a YouTube or Spotify link first.', 'error');
      urlInput.focus();
      return;
    }
    if (!isSupportedLink(url)) {
      setStatus('That does not look like a supported YouTube/Spotify link.', 'error');
      return;
    }

    const rawName = nameInput.value.trim();
    const safeName = sanitizeName(rawName) || sanitizeName((currentInfo && currentInfo.title) || 'track') || 'track';
    nameInput.value = safeName;
    const saveDir = (saveDirInput.value || '').trim();

    setBusy(true);
    setProgress({ percent: 0, status_text: 'Starting...', speed: '—', eta: '—' });
    setStatus('Starting conversion...');

    try {
      const startRes = await startJobWithRetry({ url: url, filename: safeName, save_dir: saveDir });
      const contentType = (startRes.headers.get('content-type') || '').toLowerCase();
      const startData = contentType.includes('application/json')
        ? await startRes.json().catch(() => ({}))
        : {};
      if (!startRes.ok) {
        if (startRes.status === 404 || startRes.status === 405) {
          // Older server without the job API: fall back to the synchronous endpoint.
          await legacyDownload(url, safeName);
          return;
        }
        if (startRes.status === 401) {
          throw new Error('An old Link2MP3 server is still running. Quit it and run "link2mp3" again.');
        }
        throw new Error(startData.error || `Could not start download (HTTP ${startRes.status}). Close any old Link2MP3 window and run "link2mp3" again.`);
      }
      const jobId = startData.job_id;
      if (!jobId) throw new Error('No job id returned.');

      const final = await waitForJob(jobId);

      if (final.status === 'error') {
        throw new Error(final.error || 'Download failed.');
      }

      // If saved to folder, report it. Also still offer browser download.
      if (final.saved_path) {
        setStatus('Saved to: ' + final.saved_path, 'ok');
        // Also trigger browser download if user wants? No, it's already saved.
      } else {
        // Trigger a direct browser download. Using the server URL (Content-Disposition:
        // attachment) is reliable in Safari and avoids blob-URL failures on large MP3s.
        setStatus('Downloading file to your browser...', 'ok');
        const finalName = final.filename || (safeName + '.mp3');
        const fileUrl = API_BASE + '/api/jobs/' + encodeURIComponent(jobId) + '/file';
        const a = document.createElement('a');
        a.href = fileUrl;
        a.download = finalName;
        a.rel = 'noopener';
        document.body.appendChild(a);
        a.click();
        a.remove();
        setStatus('Downloaded: ' + finalName, 'ok');
      }
    } catch (e) {
      setStatus(e.message || 'Download failed.', 'error');
    } finally {
      setBusy(false);
    }
  }

  function waitForJob(jobId) {
    return new Promise((resolve, reject) => {
      let done = false;
      const finish = (fn, val) => { if (done) return; done = true; try { es && es.close(); } catch(e){} fn(val); };

      let es;
      try {
        es = new EventSource(API_BASE + '/api/jobs/' + encodeURIComponent(jobId) + '/events');
      } catch (e) {
        // fallback to polling
        poll();
        return;
      }

      es.onmessage = (evt) => {
        try {
          const data = JSON.parse(evt.data);
          setProgress(data);
          if (data.status_text) setStatus(data.status_text);
          if (data.status === 'done') finish(resolve, data);
          if (data.status === 'error') finish(resolve, data);
        } catch (e) {}
      };

      es.onerror = () => {
        // EventSource will retry; but if job is done we might miss it. fallback poll once.
        setTimeout(async () => {
          try {
            const r = await fetch(API_BASE + '/api/jobs/' + encodeURIComponent(jobId));
            const d = await r.json();
            if (d.status === 'done' || d.status === 'error') finish(resolve, d);
          } catch (e) {}
        }, 1000);
      };

      async function poll() {
        while (!done) {
          try {
            const r = await fetch(API_BASE + '/api/jobs/' + encodeURIComponent(jobId));
            const d = await r.json();
            setProgress(d);
            if (d.status === 'done' || d.status === 'error') { finish(resolve, d); return; }
          } catch (e) {}
          await new Promise(r => setTimeout(r, 1000));
        }
      }
    });
  }

  // Wire up events
  fetchBtn.addEventListener('click', fetchInfo);
  convertBtn.addEventListener('click', convertAndDownload);

  urlInput.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') {
      e.preventDefault();
      fetchInfo();
    }
  });

  nameInput.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') {
      e.preventDefault();
      convertAndDownload();
    }
  });

  // Auto-clean filename on blur
  nameInput.addEventListener('blur', function () {
    const cleaned = sanitizeName(nameInput.value);
    if (cleaned) nameInput.value = cleaned;
  });

  // When URL changes, reset meta if it was for a different URL.
  urlInput.addEventListener('input', function () {
    if (currentInfo && urlInput.value.trim() !== (currentInfo.webpage_url || '').trim()) {
      // soft reset: keep name but clear stale meta
      // (don't be aggressive; user might be editing)
    }
  });

  // Playlist migration
  const playlistInput = document.getElementById('playlistInput');
  const loadPlaylistBtn = document.getElementById('loadPlaylistBtn');
  const scanBtn = document.getElementById('scanBtn');
  const downloadSelectedBtn = document.getElementById('downloadSelectedBtn');
  const plStatus = document.getElementById('plStatus');
  const plMeta = document.getElementById('plMeta');
  const plList = document.getElementById('plList');
  let playlistItems = [];
  let existingIds = {};

  function setPlStatus(msg, type){ plStatus.textContent = msg; plStatus.className = 'status' + (type?' '+type:''); }

  function renderPlaylist(){
    plList.innerHTML = '';
    let dupCount = 0;
    playlistItems.forEach((it, idx) => {
      const exists = !!(it.id && existingIds[it.id]);
      if (exists) dupCount++;
      const row = document.createElement('label');
      row.className = 'pl-item';
      row.innerHTML = `
        <input type="checkbox" data-idx="${idx}" ${exists ? '' : 'checked'} />
        <img class="pl-thumb" src="${it.thumbnail || ''}" alt="" loading="lazy" />
        <div style="min-width:0;flex:1">
          <div class="pl-title">${escapeHtml(it.title || '')}${exists ? '<span class="pl-badge exists">Already in folder (by YouTube ID)</span>' : ''}</div>
          <div class="pl-sub">${escapeHtml(it.uploader || '')}${it.duration_text ? ' · ' + escapeHtml(it.duration_text) : ''}${it.id ? ' · ' + escapeHtml(it.id) : ''}</div>
        </div>`;
      plList.appendChild(row);
    });
    const total = playlistItems.length;
    const selected = plList.querySelectorAll('input[type="checkbox"]:checked').length;
    plMeta.textContent = `${total} songs loaded · ${selected} selected · ${dupCount} already in destination (detected by YouTube ID)`;
    plList.onchange = () => {
      const sel = plList.querySelectorAll('input[type="checkbox"]:checked').length;
      let d=0; playlistItems.forEach(it=>{ if(it.id && existingIds[it.id]) d++; });
      plMeta.textContent = `${total} songs loaded · ${sel} selected · ${d} already in destination (detected by YouTube ID)`;
    };
  }

  function escapeHtml(s){ return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }

  async function loadPlaylist(){
    const url = (playlistInput.value || '').trim();
    if (!url) { setPlStatus('Paste a playlist link first.', 'error'); return; }
    loadPlaylistBtn.disabled = true; scanBtn.disabled = true; downloadSelectedBtn.disabled = true;
    setPlStatus('Loading playlist...');
    try {
      const res = await fetch(API_BASE + '/api/playlist?url=' + encodeURIComponent(url));
      const data = await res.json().catch(()=> ({}));
      if (!res.ok) throw new Error(data.error || 'Could not load playlist.');
      playlistItems = (data.entries || []).map(e => ({...e, selected: true}));
      existingIds = {};
      // auto-scan if save dir provided
      const saveDir = (saveDirInput.value || '').trim();
      if (saveDir) {
        try {
          const sr = await fetch(API_BASE + '/api/scan', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({save_dir: saveDir})});
          const sd = await sr.json().catch(()=>({}));
          if (sr.ok) existingIds = sd.ids || {};
        } catch(e) {}
      }
      renderPlaylist();
      setPlStatus(`Loaded "${data.title || 'Playlist'}" (${playlistItems.length} songs).`, 'ok');
    } catch(e) {
      setPlStatus(e.message || 'Failed to load playlist.', 'error');
    } finally {
      loadPlaylistBtn.disabled = false; scanBtn.disabled = false; downloadSelectedBtn.disabled = false;
    }
  }

  async function scanDestination(){
    const saveDir = (saveDirInput.value || '').trim();
    if (!saveDir) { setPlStatus('Set a Save to folder path first.', 'error'); return; }
    scanBtn.disabled = true;
    setPlStatus('Scanning destination for existing songs (by YouTube ID)...');
    try {
      const sr = await fetch(API_BASE + '/api/scan', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({save_dir: saveDir})});
      const sd = await sr.json().catch(()=>({}));
      if (!sr.ok) throw new Error(sd.error || 'Scan failed.');
      existingIds = sd.ids || {};
      renderPlaylist();
      setPlStatus(`Scan complete. Found ${Object.keys(existingIds).length} existing downloaded IDs in destination.`, 'ok');
    } catch(e) {
      setPlStatus(e.message || 'Scan failed.', 'error');
    } finally { scanBtn.disabled = false; }
  }

  async function downloadSelected(){
    const saveDir = (saveDirInput.value || '').trim();
    if (!saveDir) { setPlStatus('Set a Save to folder path first (USB/folder).', 'error'); return; }
    const checks = Array.from(plList.querySelectorAll('input[type="checkbox"]'));
    const selected = checks.filter(c=>c.checked).map(c => playlistItems[Number(c.dataset.idx)]).filter(Boolean);
    if (!selected.length) { setPlStatus('No songs selected.', 'error'); return; }
    downloadSelectedBtn.disabled = true; loadPlaylistBtn.disabled = true; scanBtn.disabled = true;
    setBusy(true);
    let okCount=0, failCount=0, skipCount=0;
    try {
      for (let i=0;i<selected.length;i++){
        const it = selected[i];
        if (it.id && existingIds[it.id]) { skipCount++; setPlStatus(`Skipping (${i+1}/${selected.length}) already exists: ${it.title}`); continue; }
        setPlStatus(`Downloading ${i+1}/${selected.length}: ${it.title}`);
        setProgress({percent: (i/selected.length)*100, status_text:`${i+1}/${selected.length} ${it.title}`, speed:'—', eta:'—'});
        try {
          const startRes = await fetch(API_BASE + '/api/jobs/start', {
            method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({ url: it.url || ('https://www.youtube.com/watch?v='+it.id), filename: sanitizeName(it.title)||'track', save_dir: saveDir, video_id: it.id || '' })
          });
          const startData = await startRes.json().catch(()=>({}));
          if (!startRes.ok) throw new Error(startData.error || 'Start failed');
          const final = await waitForJob(startData.job_id);
          if (final.status === 'done') { okCount++; if (it.id) existingIds[it.id] = {filename: final.filename}; setPlStatus(`Saved ${i+1}/${selected.length}: ${final.filename}`, 'ok'); }
          else { failCount++; setPlStatus(`Failed ${i+1}/${selected.length}: ${it.title} (${final.error||'error'})`, 'error'); }
        } catch(e) { failCount++; setPlStatus(`Failed ${i+1}/${selected.length}: ${it.title}`, 'error'); }
      }
      setProgress({percent:100, status_text:'Playlist done', speed:'—', eta:'—'});
      setPlStatus(`Playlist done. Downloaded: ${okCount}, Failed: ${failCount}, Skipped: ${skipCount}.`, failCount? 'error':'ok');
      renderPlaylist();
    } finally {
      setBusy(false);
      downloadSelectedBtn.disabled = false; loadPlaylistBtn.disabled = false; scanBtn.disabled = false;
    }
  }

  if (loadPlaylistBtn) loadPlaylistBtn.addEventListener('click', loadPlaylist);
  if (scanBtn) scanBtn.addEventListener('click', scanDestination);
  if (downloadSelectedBtn) downloadSelectedBtn.addEventListener('click', downloadSelected);

  // Donation QR modal
  const qrButton = document.getElementById('qrButton');
  const qrModal = document.getElementById('qrModal');
  const qrModalBackdrop = document.getElementById('qrModalBackdrop');
  const qrClose = document.getElementById('qrClose');
  function openQr(){ if(qrModal){ qrModal.classList.add('show'); qrModal.setAttribute('aria-hidden','false'); } }
  function closeQr(){ if(qrModal){ qrModal.classList.remove('show'); qrModal.setAttribute('aria-hidden','true'); } }
  if (qrButton) qrButton.addEventListener('click', openQr);
  if (qrModalBackdrop) qrModalBackdrop.addEventListener('click', closeQr);
  if (qrClose) qrClose.addEventListener('click', closeQr);
  document.addEventListener('keydown', (e)=>{ if(e.key === 'Escape') closeQr(); });

  // Initial server check
  checkServer();
})();
