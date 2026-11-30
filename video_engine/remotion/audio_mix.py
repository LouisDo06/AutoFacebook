import array
import wave

def mix_audio(plan, source, stage, ff):
    fps = plan["fps"]
    rate, channels = 48000, 2
    total_samples = round(plan["durationInFrames"] * rate / fps)
    timeline = array.array("h", [0]) * (total_samples * channels)
    for index, segment in enumerate(plan["audio"]):
        duration = segment["frames"] / fps
        file = stage / f"line{index+1}.wav"
        ff("-i", source, "-ss", segment["sourceIn"], "-t", duration, "-vn", "-ar", rate,
           "-ac", channels,
           "-c:a", "pcm_s16le", file)
        with wave.open(str(file), "rb") as wav:
            samples = array.array("h", wav.readframes(wav.getnframes()))
        start = round(segment["startFrame"] * rate / fps) * channels
        expected = round(duration * rate) * channels
        if abs(len(samples) - expected) > channels or start + len(samples) > len(timeline):
            raise ValueError(f"Audio boundary mismatch in clip {index+1}")
        fade = round(rate * 0.01)
        for i in range(fade):
            gain = i / fade
            for channel in range(channels):
                left = i * channels + channel
                right = len(samples) - channels * (i + 1) + channel
                samples[left] = round(samples[left] * gain)
                samples[right] = round(samples[right] * gain)
        timeline[start:start+len(samples)] = samples
    raw = stage / "mix_raw.wav"
    with wave.open(str(raw), "wb") as wav:
        wav.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(timeline.tobytes())
    ff("-i", raw, "-af", "loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000",
       "-t", plan["durationInFrames"]/fps, "-c:a", "pcm_s24le", stage/"mix.wav")
