import webrtcvad

class VADProcessor:
    """
    WebRTC-based VAD. Works with 20ms frames at 16kHz, mono, 16-bit.
    Strategy: accumulate frames and detect 'end of speech' after
    N consecutive non-voiced frames once voice has been detected.

    Turn audio is stored internally: process() returns the COMPLETE turn
    in the chunk where 'speech_end' occurs. If the caller assembled the turn,
    previous chunks would be lost.
    """
    def __init__(self, aggressiveness=2, silence_ms=700, sample_rate=16000):
        self.vad = webrtcvad.Vad(aggressiveness)
        self.sample_rate = sample_rate
        self.frame_ms = 20
        self.frame_bytes = int(sample_rate * self.frame_ms / 1000) * 2  # 16-bit
        self.silence_frames_needed = silence_ms // self.frame_ms

        self._buffer = bytearray()
        self._utterance = bytearray()
        self._voiced_frames = 0
        self._silent_frames = 0
        self._speaking = False

    def process(self, chunk: bytes) -> dict:
        """
        Receives audio bytes (any size) and returns:
        { 'event': 'speech_start' | 'speech_end' | None, 'audio': bytes }

        On 'speech_start' returns b""; on 'speech_end' returns complete
        turn audio (speech + trailing silence).
        """
        self._buffer.extend(chunk)
        events = {"event": None, "audio": b""}

        while len(self._buffer) >= self.frame_bytes:
            frame = bytes(self._buffer[:self.frame_bytes])
            del self._buffer[:self.frame_bytes]

            is_speech = self.vad.is_speech(frame, self.sample_rate)

            if is_speech:
                self._voiced_frames += 1
                self._silent_frames = 0
                if not self._speaking and self._voiced_frames >= 3:
                    self._speaking = True
                    self._utterance = bytearray(frame)
                    events["event"] = "speech_start"
                elif self._speaking:
                    self._utterance.extend(frame)
            else:
                if self._speaking:
                    self._silent_frames += 1
                    # Keep silent frame: last words often have energy drop;
                    # without this it gets cut off.
                    self._utterance.extend(frame)
                    if self._silent_frames >= self.silence_frames_needed:
                        self._speaking = False
                        self._voiced_frames = 0
                        events["event"] = "speech_end"
                        events["audio"] = bytes(self._utterance)
                        self._utterance = bytearray()

        return events
