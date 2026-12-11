const startBtn = document.getElementById('start');
const stopBtn = document.getElementById('stop');
const tokenInput = document.getElementById('token');
const log = document.getElementById('log');

let ws, audioCtx, micStream, processor, mute;
let speaking = false;
let speakingUntil = 0;
let sessionToken = '';
const TARGET_RATE = 16000;

function logLine(cls, text) {
  const p = document.createElement('p');
  p.className = cls;
  p.textContent = text; // no HTML injection
  log.appendChild(p);
  log.scrollTop = log.scrollHeight;
}

function downsampleTo16k(float32, inputRate) {
  if (inputRate === TARGET_RATE) return float32;
  const ratio = inputRate / TARGET_RATE;
  const newLen = Math.floor(float32.length / ratio);
  const out = new Float32Array(newLen);
  let i = 0, j = 0;
  while (j < newLen) {
    out[j] = float32[Math.floor(i)];
    i += ratio; j++;
  }
  return out;
}

function floatToInt16(f32) {
  const buf = new ArrayBuffer(f32.length * 2);
  const view = new DataView(buf);
  for (let i = 0; i < f32.length; i++) {
    let s = Math.max(-1, Math.min(1, f32[i]));
    view.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
  }
  return buf;
}

function getSessionToken() {
  const typed = tokenInput.value.trim();
  if (typed) {
    sessionStorage.setItem('voiceAgentToken', typed);
    return typed;
  }
  return sessionStorage.getItem('voiceAgentToken') || '';
}

function handleServerMessage(ev) {
  try {
    if (typeof ev.data === 'string') {
      const msg = JSON.parse(ev.data);
      if (msg.type === 'transcript') {
        logLine('user', '👤 ' + String(msg.user || '').slice(0, 4000));
        logLine('ai', '🤖 ' + String(msg.assistant || '').slice(0, 1200));
      }
    } else {
      const blob = new Blob([ev.data], { type: 'audio/wav' });
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.play()
        .then(() => { speaking = true; speakingUntil = 0; })
        .catch(err => logLine('error', `⚠️ Couldn't play audio: ${String(err.message || err).slice(0, 200)}`));
      audio.onended = () => {
        speaking = false;
        speakingUntil = performance.now() + 500;
        URL.revokeObjectURL(url);
      };
      audio.onerror = () => {
        speaking = false;
        URL.revokeObjectURL(url);
      };
    }
  } catch {
    // Ignore malformed frames safely.
  }
}

async function start() {
  stop();
  sessionToken = getSessionToken();
  if (!sessionToken) {
    logLine('error', '⚠️ Access token is required.');
    return;
  }

  const wsProto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${wsProto}//${location.host}/ws`;
  // No token in URL query. Sec-WebSocket-Protocol carries auth; never wildcard CORS.
  ws = new WebSocket(wsUrl, ['voice-agent', `auth.${sessionToken}`]);
  ws.binaryType = 'arraybuffer';

  ws.onopen = () => logLine('ai', '🎙️ Listening…');
  ws.onmessage = handleServerMessage;
  ws.onerror = () => logLine('error', '⚠️ WebSocket error.');
  ws.onclose = () => {
    speaking = false;
    stopButtons(false);
  };

  micStream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
  });
  audioCtx = new AudioContext();
  const src = audioCtx.createMediaStreamSource(micStream);
  processor = audioCtx.createScriptProcessor(4096, 1, 1);

  processor.onaudioprocess = (e) => {
    if (speaking || performance.now() < speakingUntil) return;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const input = e.inputBuffer.getChannelData(0);
    const down = downsampleTo16k(input, audioCtx.sampleRate);
    const pcm = floatToInt16(down);
    ws.send(pcm);
  };

  mute = audioCtx.createGain();
  mute.gain.value = 0;
  src.connect(processor);
  processor.connect(mute);
  mute.connect(audioCtx.destination);

  startBtn.disabled = true;
  stopBtn.disabled = false;
}

function stopButtons(listening) {
  startBtn.disabled = !listening;
  stopBtn.disabled = listening;
}

function stop() {
  if (mute) mute.disconnect();
  if (processor) processor.disconnect();
  if (audioCtx) audioCtx.close();
  if (micStream) micStream.getTracks().forEach(t => t.stop());
  if (ws && ws.readyState === WebSocket.OPEN) ws.close();
  ws = undefined;
  micStream = undefined;
  processor = undefined;
  mute = undefined;
  audioCtx = undefined;
  speaking = false;
  speakingUntil = 0;
  startBtn.disabled = false;
  stopBtn.disabled = true;
}

startBtn.onclick = async () => {
  try {
    await start();
  } catch (err) {
    logLine('error', `⚠️ Couldn't start: ${String(err.message || err).slice(0, 200)}`);
    stop();
  }
};
stopBtn.onclick = stop;
