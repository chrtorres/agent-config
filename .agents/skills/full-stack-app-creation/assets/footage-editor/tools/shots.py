"""Find the shots in an edited video and cut one out as its own clip.

An edited video (a promo, a highlight reel, a vlog) is many shots joined by
cuts. Style learning, pose tracking and the editor's motion tools all assume
one continuous camera, so a multi-shot video needs its shots separated first.

Detection works on small decoded frames. Two frames are compared in two ways:
how different their hue/saturation histograms are (robust to motion inside a
shot) and how different their reduced pictures are after removing brightness
offset and gain (robust to two shots that share colours, and blind to a
uniform flash). A frame's novelty is its smallest distance to any of the
previous LOOKBACK frames, so a strobe or an LED wall that returns to an
earlier look scores low while a real cut, which matches none of them, scores
high. A cut is a frame whose novelty stands far above the novelty around it,
so a whip pan, which raises it for many frames in a row, is not taken for a
cut. Very short shots are merged into a neighbour unless the jump is
unmistakable.

Usage:
  shots.py detect VIDEO SHOTS.json [--min-seconds 0.1]
  shots.py extract VIDEO START END OUTPUT.mp4
  shots.py sheet VIDEO SHOTS.json SHEET.jpg
"""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

import av
import cv2
import numpy as np

if __package__:
    from .progress import Progress, frame_total
else:
    from progress import Progress, frame_total

SMALL = (96, 54)
HARD_DISTANCE = .55        # a distance this large is a cut whatever its neighbours
LOCAL_RADIUS = 12          # frames either side used for the adaptive threshold
LOCAL_FACTOR = 4.          # a cut stands this many robust deviations above its neighbours
FLOOR = .18                # and is at least this distant
LOOKBACK = 8               # frames a new frame must differ from to count as a cut


def _histogram(rgb):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
    return cv2.normalize(hist, hist).flatten()


def _distance(first, second):
    colour = 1-max(0., cv2.compareHist(first[0], second[0], cv2.HISTCMP_CORREL))
    picture = float(np.abs(first[1]-second[1]).mean())/2
    return math.sqrt(colour*min(1., picture))


def frame_distances(path, progress=None):
    """Per-frame novelty against the previous frames, presentation times and mean frame colours."""
    report = progress or Progress()
    distances, times, colours = [], [], []
    recent = []
    with av.open(str(path)) as movie:
        stream = movie.streams.video[0]
        stream.thread_type = "AUTO"
        total = frame_total(stream)
        for index, frame in enumerate(movie.decode(stream)):
            small = frame.reformat(width=SMALL[0], height=SMALL[1], format="rgb24").to_ndarray()
            gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)/255
            # Zero mean, unit contrast: a flash or exposure change leaves the picture unchanged.
            gray = (gray-gray.mean())/max(.03, float(gray.std()))
            current = (_histogram(small), gray)
            times.append(float(frame.pts*frame.time_base) if frame.pts is not None else index*float(stream.average_rate**-1))
            colours.append(small.reshape(-1, 3).mean(axis=0))
            distances.append(min((_distance(old, current) for old in recent), default=0.))
            recent = [*recent[-(LOOKBACK-1):], current]
            if total:
                report.update(1000*min(1, (index+1)/total), 1000, label=f"Finding shots: frame {index+1} of {total}")
    return np.array(distances), np.array(times), np.array(colours)


def find_cuts(distances, fps, min_seconds=.1):
    """Frame indexes that start a new shot (index 0 excluded)."""
    count = len(distances)
    cuts = []
    for index in range(1, count):
        value = distances[index]
        if value < FLOOR:
            continue
        low, high = max(1, index-LOCAL_RADIUS), min(count, index+LOCAL_RADIUS+1)
        around = np.concatenate([distances[low:index], distances[index+1:high]])
        if len(around) == 0:
            continue
        median = float(np.median(around))
        deviation = float(np.median(np.abs(around-median)))*1.4826+.02
        peak = value >= distances[max(1, index-1):index+2].max()
        if peak and (value >= HARD_DISTANCE or value > median+LOCAL_FACTOR*deviation):
            cuts.append(index)
    # Merge shots shorter than min_seconds into a neighbour, keeping the stronger cut.
    shortest = max(1, int(round(min_seconds*fps)))
    # A cut whose novelty reaches HARD_DISTANCE is kept however short the shot,
    # so a rapid-fire montage keeps its one-frame shots.
    merged = []
    for index in cuts:
        if merged and index-merged[-1] < shortest and not (
                distances[index] >= HARD_DISTANCE and distances[merged[-1]] >= HARD_DISTANCE):
            if distances[index] > distances[merged[-1]]:
                merged[-1] = index
            continue
        merged.append(index)
    return merged


def detect(path, min_seconds=.1, progress=None):
    distances, times, colours = frame_distances(path, progress)
    if len(times) == 0:
        raise ValueError("The video has no decodable frames.")
    step = float(np.median(np.diff(times))) if len(times) > 1 else 1/30
    fps = 1/step if step > 0 else 30.
    cuts = find_cuts(distances, fps, min_seconds)
    bounds = [0, *cuts, len(times)]
    shots = []
    for number, (first, end) in enumerate(zip(bounds, bounds[1:])):
        last = end-1
        shot_colour = colours[first:end].mean(axis=0)
        inner = distances[first+1:end]
        shots.append({
            "index": number, "first_frame": int(first), "last_frame": int(last),
            "start": round(float(times[first]), 6), "end": round(float(times[last])+step, 6),
            "seconds": round(float(times[last]-times[first]+step), 6),
            "cut_strength": round(float(distances[first]), 4) if first else None,
            # Mean frame-to-frame change inside the shot: high for whip pans, flashes and fast action.
            "activity": round(float(inner.mean()), 4) if len(inner) else 0.,
            "mean_rgb": [round(float(v), 1) for v in shot_colour],
        })
    return {"video_frames": len(times), "fps": round(fps, 6), "cuts": len(cuts), "shots": shots}


def extract(path, start, end, output):
    """Re-encode [start, end) seconds to a standalone H.264/AAC MP4 the editor accepts.

    Frames keep their timing relative to the first kept frame. Quality is high
    (CRF 12) so the clip measures like its source; audio is re-encoded to AAC
    for the same span.
    """
    output = Path(output)
    output.unlink(missing_ok=True)
    written = 0
    with av.open(str(path)) as movie, av.open(str(output), "w") as result:
        source = movie.streams.video[0]
        source.thread_type = "AUTO"
        audio_in = movie.streams.audio[0] if movie.streams.audio else None
        rate = source.average_rate or Fraction(30)
        video = result.add_stream("libx264", rate=rate, options={"crf": "12", "preset": "medium"})
        video.width, video.height = source.codec_context.width, source.codec_context.height
        video.pix_fmt = "yuv420p"
        video.time_base = Fraction(1, int(rate.numerator)) if rate.denominator == 1 else Fraction(rate.denominator, rate.numerator*100)
        audio_out = None
        if audio_in is not None:
            audio_out = result.add_stream("aac", rate=audio_in.codec_context.sample_rate)
            audio_out.layout = audio_in.codec_context.layout
        movie.seek(max(0, int((start-2)/source.time_base)), stream=source, backward=True)
        origin = None
        for frame in movie.decode(source):
            t = float(frame.pts*frame.time_base)
            if t < start-1e-6:
                continue
            if t >= end-1e-6:
                break
            origin = t if origin is None else origin
            image = av.VideoFrame.from_ndarray(frame.to_ndarray(format="rgb24"), format="rgb24").reformat(format="yuv420p")
            image.pts = int(round((t-origin)/video.time_base))
            image.time_base = video.time_base
            for packet in video.encode(image):
                result.mux(packet)
            written += 1
        for packet in video.encode():
            result.mux(packet)
        if audio_out is not None and origin is not None:
            movie.seek(max(0, int((start-2)/audio_in.time_base)), stream=audio_in, backward=True)
            resampler = av.AudioResampler(format=audio_out.codec_context.format, layout=audio_out.layout,
                                          rate=audio_out.rate)
            samples_written = 0
            for frame in movie.decode(audio_in):
                t = float(frame.pts*frame.time_base)
                frame_end = t+frame.samples/frame.sample_rate
                if frame_end <= origin:
                    continue
                if t >= origin+written/float(rate):
                    break
                array = frame.to_ndarray()
                skip = max(0, int(round((origin-t)*frame.sample_rate)))
                limit = int(round((origin+written/float(rate)-t)*frame.sample_rate))
                array = array[..., skip:limit] if array.ndim == 2 else array[skip:limit]
                if array.shape[-1] == 0:
                    continue
                piece = av.AudioFrame.from_ndarray(np.ascontiguousarray(array), format=frame.format.name,
                                                   layout=frame.layout.name)
                piece.sample_rate = frame.sample_rate
                for converted in resampler.resample(piece):
                    converted.pts = samples_written
                    samples_written += converted.samples
                    for packet in audio_out.encode(converted):
                        result.mux(packet)
            for packet in audio_out.encode():
                result.mux(packet)
    if written == 0:
        output.unlink(missing_ok=True)
        raise ValueError("No frames fall inside the requested span.")
    return {"frames": written, "start": start, "end": end, "output": str(output)}


def contact_sheet(path, shots, output, columns=6, width=320):
    """One middle frame per shot with its number and time, for choosing a shot by eye."""
    tiles = []
    height = round(width*9/16)
    with av.open(str(path)) as movie:
        stream = movie.streams.video[0]
        for shot in shots["shots"]:
            middle = (shot["start"]+shot["end"])/2
            movie.seek(max(0, int((middle-1)/stream.time_base)), stream=stream, backward=True)
            tile = np.zeros((height, width, 3), np.uint8)
            for frame in movie.decode(stream):
                if float(frame.pts*frame.time_base) >= middle-1e-3:
                    rgb = frame.to_ndarray(format="rgb24")
                    scale = min(width/rgb.shape[1], height/rgb.shape[0])
                    small = cv2.resize(rgb, (round(rgb.shape[1]*scale), round(rgb.shape[0]*scale)), interpolation=cv2.INTER_AREA)
                    y, x = (height-small.shape[0])//2, (width-small.shape[1])//2
                    tile[y:y+small.shape[0], x:x+small.shape[1]] = small
                    break
            label = f"#{shot['index']}  {shot['start']:.2f}-{shot['end']:.2f}s"
            cv2.rectangle(tile, (0, 0), (width, 22), (0, 0, 0), -1)
            cv2.putText(tile, label, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, .5, (255, 255, 255), 1, cv2.LINE_AA)
            tiles.append(tile)
    while len(tiles) % columns:
        tiles.append(np.zeros((height, width, 3), np.uint8))
    rows = [np.hstack(tiles[i:i+columns]) for i in range(0, len(tiles), columns)]
    cv2.imwrite(str(output), cv2.cvtColor(np.vstack(rows), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 82])


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = cli.add_subparsers(dest="command", required=True)
    find = commands.add_parser("detect")
    find.add_argument("video", type=Path)
    find.add_argument("shots", type=Path)
    find.add_argument("--min-seconds", type=float, default=.1)
    cut = commands.add_parser("extract")
    cut.add_argument("video", type=Path)
    cut.add_argument("start", type=float)
    cut.add_argument("end", type=float)
    cut.add_argument("output", type=Path)
    sheet = commands.add_parser("sheet")
    sheet.add_argument("video", type=Path)
    sheet.add_argument("shots", type=Path)
    sheet.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        if args.command == "detect":
            found = detect(args.video, args.min_seconds)
            args.shots.write_text(json.dumps(found, indent=1))
            print(json.dumps({"cuts": found["cuts"], "shots": len(found["shots"])}))
        elif args.command == "extract":
            print(json.dumps(extract(args.video, args.start, args.end, args.output)))
        else:
            contact_sheet(args.video, json.loads(args.shots.read_text()), args.output)
    except (ValueError, OSError, av.FFmpegError) as error:
        cli.exit(1, f"{error}\n")


if __name__ == "__main__":
    sys.exit(main())
