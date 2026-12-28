"use strict";

function createVoiceControls({ field, onGateChange }) {
  const get = (id) => document.getElementById(id);
  const start = get("mic-start");
  const stop = get("mic-stop");
  const language = get("voice-language");
  const replay = get("voice-replay");
  const stopSpeech = get("voice-stop");
  const mute = get("voice-mute");
  const auto = get("voice-auto");
  const notice = get("voice-status");
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synthesis = window.speechSynthesis;
  const canSpeak = Boolean(synthesis && window.SpeechSynthesisUtterance);
  const canListen = Boolean(Recognition && window.isSecureContext);
  let active = null;
  let timeout = null;
  let speech = null;
  let reply = "";
  let voiceDraft = false;
  let uncertain = null;
  let busy = true;
  let muted = false;

  const compare = (text) => text.trim().replace(/\s+/g, " ").toLowerCase();
  const blocked = () => Boolean(active || uncertain !== null);

  function sync() {
    start.disabled = busy || !canListen || Boolean(active);
    stop.disabled = !active;
    language.disabled = busy || Boolean(active);
    auto.disabled = !canSpeak;
    replay.disabled = !canSpeak || !reply || muted || Boolean(active);
    stopSpeech.disabled = !speech;
    mute.disabled = !canSpeak;
    mute.setAttribute("aria-pressed", String(muted));
    onGateChange(blocked());
  }

  function release(recognition) {
    if (active !== recognition) return false;
    window.clearTimeout(timeout);
    active = null;
    sync();
    return true;
  }

  function abort(message) {
    if (!active) return;
    const recognition = active;
    release(recognition);
    try { recognition.abort(); } catch { /* Browser has already stopped. */ }
    if (message) notice.textContent = message;
  }

  function stopPlayback() {
    if (speech) {
      speech = null;
      synthesis.cancel();
      sync();
    }
  }

  function speak() {
    if (!canSpeak || !reply || muted || active) return;
    stopPlayback();
    const lang = /[\u0900-\u097f]/.test(reply) ? "hi-IN" : "en-IN";
    const voices = synthesis.getVoices().filter((voice) => voice.localService);
    const selected = voices.find((voice) => voice.lang.toLowerCase() === lang.toLowerCase())
      || voices.find((voice) => voice.lang.toLowerCase().startsWith(lang.slice(0, 2)));
    if (!selected) {
      notice.textContent = "No local voice is available for this reply. The reply is visible in chat.";
      return;
    }
    const utterance = new SpeechSynthesisUtterance(reply);
    utterance.lang = selected.lang;
    utterance.voice = selected;
    speech = utterance;
    utterance.onend = () => {
      if (speech !== utterance) return;
      speech = null;
      sync();
    };
    utterance.onerror = () => {
      if (speech !== utterance) return;
      notice.textContent = "Speech playback failed. You can read the reply in chat.";
      utterance.onend();
    };
    try {
      synthesis.speak(utterance);
      sync();
    } catch {
      utterance.onerror();
    }
  }

  start.addEventListener("click", () => {
    if (!canListen || busy || active) return;
    stopPlayback();
    let recognition;
    try {
      recognition = new Recognition();
      recognition.lang = language.value;
      recognition.continuous = false;
      recognition.interimResults = false;
      active = recognition;
      notice.textContent = "Starting the microphone…";
      sync();
      recognition.onstart = () => {
        if (active === recognition) notice.textContent = "Listening… Use Stop microphone to finish.";
      };
      recognition.onresult = (event) => {
        if (active !== recognition) return;
        const result = event.results[event.resultIndex];
        if (!result?.isFinal) return;
        const transcript = (result[0]?.transcript || "").trim();
        if (!transcript) {
          abort("No speech was recognized. Try again or type your message.");
          return;
        }
        const letters = new Set(transcript.toLowerCase().match(/\p{L}/gu) || []);
        const score = result[0].confidence;
        const reliable = Number.isFinite(score) && score >= 0.55 && letters.size > 1
          && transcript.length <= field.maxLength;
        field.value = transcript.slice(0, field.maxLength);
        voiceDraft = true;
        uncertain = reliable ? null : compare(field.value);
        abort(reliable
          ? "Transcript ready. Review it, then press Send."
          : "I couldn’t make out the speech clearly. Edit the transcript to clarify before sending, or try again.");
        field.focus();
      };
      recognition.onerror = (event) => {
        if (!release(recognition)) return;
        const errors = {
          "not-allowed": "Microphone access was denied. You can still type your message.",
          "service-not-allowed": "The browser disallowed speech recognition. You can still type your message.",
          "audio-capture": "No microphone was available. You can still type your message.",
          "no-speech": "No speech was recognized. Try again or type your message.",
          network: "The browser speech service was unavailable. You can still type your message.",
        };
        notice.textContent = errors[event.error] || "Speech recognition ended. You can still type your message.";
      };
      recognition.onend = () => {
        if (release(recognition)) notice.textContent = "No transcript was received. Try again or type your message.";
      };
      recognition.start();
      if (active === recognition) timeout = window.setTimeout(() => {
        abort("The microphone timed out. Try a short phrase or type your message.");
      }, 12000);
    } catch {
      abort();
      notice.textContent = "The microphone could not start. You can still type your message.";
    }
  });
  stop.addEventListener("click", () => {
    if (!active) return;
    const recognition = active;
    notice.textContent = "Finishing speech recognition…";
    window.clearTimeout(timeout);
    try {
      recognition.stop();
      if (active === recognition) timeout = window.setTimeout(() => {
        abort("No transcript was received. Try again or type your message.");
      }, 2500);
    } catch {
      abort("Speech recognition stopped. You can still type your message.");
    }
  });
  field.addEventListener("input", () => {
    abort("Microphone stopped while you edited the message.");
    if (uncertain !== null && compare(field.value) !== uncertain && /\p{L}/u.test(field.value)) {
      uncertain = null;
      notice.textContent = "Transcript edited. Review it, then press Send.";
    }
    if (!field.value.trim()) {
      uncertain = null;
      voiceDraft = false;
    }
    sync();
  });
  replay.addEventListener("click", speak);
  stopSpeech.addEventListener("click", stopPlayback);
  mute.addEventListener("click", () => {
    muted = !muted;
    if (muted) stopPlayback();
    mute.textContent = muted ? "Unmute audio" : "Mute audio";
    sync();
  });
  auto.addEventListener("change", () => {
    if (!auto.checked) stopPlayback();
  });
  window.addEventListener("pagehide", () => {
    abort();
    stopPlayback();
  });

  return {
    blocked,
    source: () => voiceDraft ? "voice" : "text",
    busy(value) {
      busy = value;
      if (busy) abort("Microphone stopped.");
      sync();
    },
    clearDraft() {
      abort();
      uncertain = null;
      voiceDraft = false;
      notice.textContent = canListen ? "" : "Microphone recognition is unavailable here. Use typed messages.";
      sync();
    },
    reset() {
      stopPlayback();
      reply = "";
      auto.checked = false;
      this.clearDraft();
    },
    reply(text) {
      reply = text;
      if (auto.checked) speak();
      sync();
    },
  };
}
