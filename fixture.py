from pathlib import Path
from PIL import Image
import imageio_ffmpeg

def generate(folder):
    folder.mkdir(exist_ok=True)
    frames = []
    for name, color in [("warm", "#ec2438"), ("cool", "#244cdc")]:
        image = Image.new("RGB", (320, 192), color)
        image.save(folder / (name + ".png"))
        frames.append(image.tobytes())
    writer = imageio_ffmpeg.write_frames(str(folder / "switch.mp4"), (320, 192), fps=10)
    next(writer)
    for frame in frames:
        for _ in range(20):
            writer.send(frame)
    writer.close()


if __name__ == "__main__":
    generate(Path("samples"))
