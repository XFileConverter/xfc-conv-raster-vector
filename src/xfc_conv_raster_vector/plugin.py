"""Converter entry point, declared in pyproject.toml under [tool.xfc.converter].

The Converter API comes from xfc-core, which the manager puts on the path at runtime
(and `uv sync` installs for development). This module is imported only inside a worker
process, so importing heavy dependencies at the top is fine.
"""

from __future__ import annotations

from xfc_core.converter import Converter, Job, Progress, Result
from xfc_format_raster import Raster
from xfc_format_vector import Vector, parse_svg


class RasterVectorConverter(Converter):
    """A converter between raster (xfc/raster) and vector (xfc/vector) images."""

    def convert(self, job: Job, progress: Progress) -> Result:
        # job.source / job.target: format ids of this step
        # job.input / job.output:  paths (or objects, for internal xfc/* formats)
        # job.options:            validated options for this conversion
        warnings: list[str] = []

        if job.target != "xfc/vector" or job.source != "xfc/raster":
            raise ValueError(f"unsupported step {job.source} → {job.target}")

        r = job.input
        width, height = r.width, r.height

        svg_frames = []

        for i in range(len(r.frames)):
            svg_frame_body = "".join(
                f'<rect x="{x}" y="{y}" width="1" height="1" '
                f'fill="rgba({r}, {g}, {b}, {a / 255.0})"/>'
                for x, y, (r, g, b, a) in iter_rgba(r, frame=0)
            )

            svg_frame = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}">{svg_frame_body}</svg>'
            )

            svg_frames.append(parse_svg(svg_frame, name=f"frame_{i}"))

        return Result(warnings=warnings, object=Vector(svg_frames))


def iter_rgba(raster: Raster, frame: int = 0):
    """Yield (x, y, (r, g, b, a)) for every pixel, 8-bit 0-255 per channel."""
    data = memoryview(raster.frames[frame].data)
    if raster.bit_depth == 16:
        data = data.cast("H")  # 16-bit little-endian samples
        # (on a little-endian machine; that covers x86/ARM, so effectively everywhere)
    ch = raster.channels
    shift = 8 if raster.bit_depth == 16 else 0  # reduce 16-bit to 8-bit
    mode = raster.mode
    w = raster.width

    for y in range(raster.height):
        row = y * w * ch
        for x in range(w):
            i = row + x * ch
            px = [v >> shift for v in data[i : i + ch]]
            if mode == "RGBA":
                rgba = tuple(px)
            elif mode == "RGB":
                rgba = (px[0], px[1], px[2], 255)
            elif mode == "L":
                rgba = (px[0], px[0], px[0], 255)
            elif mode == "LA":
                rgba = (px[0], px[0], px[0], px[1])
            else:  # CMYK (naive conversion, ignores the ICC profile)
                c, m, ye, k = px
                rgba = (
                    (255 - c) * (255 - k) // 255,
                    (255 - m) * (255 - k) // 255,
                    (255 - ye) * (255 - k) // 255,
                    255,
                )
            yield x, y, rgba
