import io, json, os, textwrap, zipfile, datetime
os.environ.setdefault("MPLCONFIGDIR", "/tmp")
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, to_rgb
from matplotlib.patches import Patch, Rectangle
import numpy as np, rasterio, shapefile
from rasterio.io import MemoryFile
from rasterio.warp import reproject, calculate_default_transform, transform_bounds, Resampling
from rasterio.transform import from_bounds
from shapely.geometry import shape
from shapely.ops import unary_union
from rasterio.features import geometry_mask
from shapely.ops import transform as shp_transform
from pyproj import Transformer, CRS

BLUE = "#065784"
DEM = "/vsicurl/https://pub-4b78ab5a5e414713b955eb52f6a440c1.r2.dev/DEM/nigeria_dem.vrt"
LULC = {1: ("Vegetation", "#2e7d32"), 2: ("Water", "#1e78d2"), 3: ("Built up Area", "#e60000"),
        4: ("Farmland", "#fdca5b"), 5: ("Bare ground", "#bdbdbd")}
PALETTE = ["#065784", "#fdca5b", "#2e7d32", "#e60000", "#8e5ea2", "#ff8c42", "#1e78d2", "#8d6e63"]

def utm(lon, lat):
    return CRS.from_epsg((32600 if lat >= 0 else 32700) + int((lon + 180) // 6) + 1)

def read_vector(name, data):
    if name.lower().endswith(".zip"):
        z = zipfile.ZipFile(io.BytesIO(data))
        if sum(i.file_size for i in z.infolist()) > 80e6:
            raise ValueError("Unzipped shapefile is too large.")
        part = {n.rsplit(".", 1)[-1].lower(): io.BytesIO(z.read(n)) for n in z.namelist()
                if n.lower().endswith((".shp", ".shx", ".dbf", ".prj"))}
        if not {"shp", "shx", "dbf", "prj"} <= part.keys():
            raise ValueError("The zip needs .shp, .shx, .dbf and .prj files.")
        crs = CRS.from_wkt(part.pop("prj").read().decode())
        sf = shapefile.Reader(**part)
        feats = [(shape(s.shape.__geo_interface__), s.record.as_dict())
                 for s in sf.iterShapeRecords() if s.shape.shapeType]
    else:
        crs = CRS.from_epsg(4326)
        gj = json.loads(data)
        feats = [(shape(f["geometry"]), f.get("properties") or {})
                 for f in gj.get("features", [gj]) if f.get("geometry")]
    if not feats:
        raise ValueError("No features found.")
    return feats, crs

def relief(bounds, crs, w, h):
    """Hillshade from the hosted DEM, reading only the window that is needed."""
    dst = np.full((h, w), np.nan, "float32")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT=30):
        with rasterio.open(DEM) as src:
            b = transform_bounds(crs, src.crs, *bounds)
            win = src.window(*b)
            oh, ow = min(h, max(2, int(win.height))), min(w, max(2, int(win.width)))
            a = src.read(1, window=win, out_shape=(oh, ow), boundless=True, fill_value=-32768,
                         resampling=Resampling.bilinear).astype("float32")
            a[(a == -32768) | (a == src.nodata)] = np.nan
            reproject(a, dst, src_transform=from_bounds(*b, ow, oh), src_crs=src.crs,
                      dst_transform=from_bounds(*bounds, w, h), dst_crs=crs,
                      src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.bilinear)
    dx, dy = (bounds[2] - bounds[0]) / w, (bounds[3] - bounds[1]) / h
    fill = np.nan_to_num(dst, nan=float(np.nanmean(dst)))
    return LightSource(315, 40).hillshade(fill, vert_exag=4, dx=dx, dy=dy)

def render(name, data, title="Map title", subtitle="", author="", credits="", writeup="",
           legend_title="Legend", field="", nodata=None, fmt="png", dpi=150,
           aoi=None, orientation="portrait", colors=None):
    handles, warnings, classes, colors = [], [], [], colors or {}
    raster = name.lower().endswith((".tif", ".tiff"))
    if raster:
        with MemoryFile(data) as mf, mf.open() as src:
            if src.width * src.height > 2e7:
                raise ValueError("Raster has too many cells.")
            if src.crs is None:
                raise ValueError("The raster has no coordinate system.")
            c = transform_bounds(src.crs, "EPSG:4326", *src.bounds)
            crs = utm((c[0] + c[2]) / 2, (c[1] + c[3]) / 2)
            tr, w, h = calculate_default_transform(src.crs, crs, src.width, src.height, *src.bounds)
            k = max(1, max(w, h) / 1400)
            w, h = int(w / k), int(h / k)
            tr = tr * tr.scale(k, k)
            arr = np.full((h, w), np.nan, "float32")
            reproject(rasterio.band(src, 1), arr, dst_transform=tr, dst_crs=crs,
                      src_nodata=nodata if nodata is not None else src.nodata,
                      dst_nodata=np.nan, resampling=Resampling.nearest)
        x0, y1 = tr.c, tr.f
        bounds = (x0, y1 + tr.e * h, x0 + tr.a * w, y1)
    else:
        feats, src_crs = read_vector(name, data)
        ll = Transformer.from_crs(src_crs, 4326, always_xy=True)
        u = np.array([shp_transform(ll.transform, g).bounds for g, _ in feats])
        crs = utm((u[:, 0].min() + u[:, 2].max()) / 2, (u[:, 1].min() + u[:, 3].max()) / 2)
        tf = Transformer.from_crs(src_crs, crs, always_xy=True).transform
        feats = [(shp_transform(tf, g), p) for g, p in feats]
        b = np.array([g.bounds for g, _ in feats])
        bounds = (b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max())

    area = None
    if aoi:
        parts, acrs = read_vector(*aoi)
        t = Transformer.from_crs(acrs, crs, always_xy=True).transform
        area = unary_union([shp_transform(t, g) for g, _ in parts])
        if area.area == 0:
            raise ValueError("The area of interest must be a polygon.")
        if raster:
            arr[geometry_mask([area], arr.shape, tr)] = np.nan
        else:
            feats = [(g.intersection(area), p) for g, p in feats]
            feats = [(g, p) for g, p in feats if not g.is_empty]
            if not feats:
                raise ValueError("The layer does not overlap the area of interest.")
        bounds = area.bounds

    wide = orientation == "landscape" or (orientation == "auto" and bounds[2] - bounds[0] > bounds[3] - bounds[1])
    W, H = (11.69, 8.27) if wide else (8.27, 11.69)
    m, foot, head = 0.12, 2.3, 0.9
    mw, mh = W - 2 * m, H - 2 * m - foot - head
    cx, cy = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
    mpi = max((bounds[2] - bounds[0]) / (mw * 0.72), (bounds[3] - bounds[1]) / (mh * 0.72), 100)
    frame = (cx - mpi * mw / 2, cy - mpi * mh / 2, cx + mpi * mw / 2, cy + mpi * mh / 2)

    fig = plt.figure(figsize=(W, H), dpi=dpi)
    ax = fig.add_axes([m / W, (m + foot) / H, mw / W, mh / H])
    try:
        pw, ph = int(mw * 110), int(mh * 110)
        ax.imshow(relief(frame, crs, pw, ph), cmap="gray", vmin=-0.3, vmax=1.15,
                  extent=(frame[0], frame[2], frame[1], frame[3]), zorder=0)
        credits = "; ".join(filter(None, [credits, "Relief: SRTM (NASA/USGS)"]))
    except Exception as e:
        warnings.append(f"Relief skipped: {e}")

    if raster:
        vals = np.unique(arr[np.isfinite(arr)])
        ext = (bounds[0], bounds[2], bounds[1], bounds[3])
        if not len(vals):
            raise ValueError("The raster has no data cells.")
        if len(vals) <= 50:
            rgba = np.zeros(arr.shape + (4,))
            total = np.isfinite(arr).sum()
            for i, v in enumerate(vals):
                label, col = LULC.get(int(v), (f"{v:g}", PALETTE[i % len(PALETTE)]))
                col = colors.get(label, col)
                classes.append([label, col])
                rgba[arr == v] = (*to_rgb(col), 0.85)
                handles.append(Patch(color=col, label=f"{label}  {100 * (arr == v).sum() / total:.1f}%"))
            ax.imshow(rgba, extent=ext, interpolation="nearest", zorder=1)
        else:
            im = ax.imshow(np.ma.masked_invalid(arr), cmap="Blues", extent=ext, alpha=0.85, zorder=1)
            cax = ax.inset_axes([0.92, 0.08, 0.025, 0.25])
            fig.colorbar(im, cax=cax).ax.set_title(legend_title, fontsize=8)
    else:
        cats = list(dict.fromkeys(str(p.get(field)) for _, p in feats)) if field else [None]
        if field and not any(field in p for _, p in feats):
            raise ValueError(f"Field '{field}' was not found.")
        if len(cats) > 20:
            raise ValueError("More than 20 categories; choose another field.")
        cols = {c: colors.get(c or legend_title, PALETTE[i % len(PALETTE)]) for i, c in enumerate(cats)}
        classes = [[c or legend_title, cols[c]] for c in cats]
        for g, p in feats:
            col = cols[str(p.get(field)) if field else None]
            for part in getattr(g, "geoms", [g]):
                if part.geom_type == "Polygon":
                    ax.fill(*part.exterior.xy, fc=col, ec="#333333", lw=0.5, alpha=0.75, zorder=2)
                    for r in part.interiors:
                        ax.plot(*r.xy, color="#333333", lw=0.5, zorder=3)
                elif part.geom_type == "LineString":
                    ax.plot(*part.xy, color=col, lw=1.2, zorder=2)
                else:
                    ax.plot(part.x, part.y, "o", color=col, ms=5, mec="white", zorder=3)
        handles = [Patch(color=cols[c], label=c or legend_title) for c in cats]

    if area is not None:
        for part in getattr(area, "geoms", [area]):
            ax.plot(*part.exterior.xy, color="#111111", lw=1.4, zorder=4)

    ax.set_xlim(frame[0], frame[2]); ax.set_ylim(frame[1], frame[3]); ax.set_aspect("auto")
    # coordinate ticks in decimal degrees
    to_ll = Transformer.from_crs(crs, 4326, always_xy=True)
    xt, yt = np.linspace(frame[0], frame[2], 6)[1:-1], np.linspace(frame[1], frame[3], 6)[1:-1]
    ax.set_xticks(xt, [f"{to_ll.transform(x, frame[1])[0]:.3f}°E" for x in xt])
    ax.set_yticks(yt, [f"{to_ll.transform(frame[0], y)[1]:.3f}°N" for y in yt], rotation=90, va="center")
    ax.tick_params(direction="in", labelsize=6.5, pad=-11, top=True, right=True)
    for s in ax.spines.values():
        s.set(linestyle=":", color="#8c8c8c")
    if handles:
        ax.legend(handles=handles, title=legend_title, loc="lower right", bbox_to_anchor=(0.98, 0.09),
                  fontsize=8, title_fontproperties={"weight": "bold", "size": 10}, framealpha=0.9)
    ax.annotate("N", (0.06, 0.93), (0.06, 0.87), xycoords="axes fraction", ha="center", fontweight="bold",
                arrowprops=dict(fc="#222222", width=3, headwidth=10))
    span = mpi * 1.7
    base = 10 ** np.floor(np.log10(span))
    L = max(k * base for k in (1, 2, 5) if k * base <= span)
    bx, by = frame[2] - L - mpi * 0.25, frame[1] + mpi * 0.25
    for i in range(2):
        ax.add_patch(Rectangle((bx + i * L / 2, by), L / 2, mpi * 0.06, fc="#222222" if i == 0 else "white",
                               ec="#222222", zorder=5))
    ax.text(bx + L / 2, by + mpi * 0.1, f"{L / 1000:g} km" if L >= 1000 else f"{L:g} m",
            ha="center", fontsize=8, zorder=5)

    def text(x, y, s, size=9, color="#222222", **kw):
        fig.text(x / W, y / H, s, fontsize=size, color=color, parse_math=False, **kw)
    text(0.25, H - 0.5, title, 18, BLUE, fontweight="bold")
    text(0.25, H - 0.8, subtitle, 11)
    logo = plt.imread(os.path.join(os.path.dirname(__file__), "logo.png"))
    la = fig.add_axes([(W - 1.9) / W, (H - 0.95) / H, 1.65 / W, 0.75 / H])
    la.imshow(logo); la.axis("off"); la.set_anchor("E")
    fig.add_artist(plt.Line2D([m / W, 1 - m / W], [(m + foot - 0.05) / H] * 2, color=BLUE, lw=1))
    text(m, m + foot - 0.3, "About this map", 11, BLUE, fontweight="bold")
    text(m, m + foot - 0.45, "\n".join(textwrap.wrap(writeup, 110 if wide else 68)[:10]), va="top")
    y = m + foot - 0.3
    for lbl, val in [("Author", author), ("Credits", credits), ("Projection", crs.name),
                     ("Date", datetime.date.today().strftime("%d %B %Y"))]:
        if val:
            lines = textwrap.wrap(val, 40)[:3]
            text(W - 2.97, y, lbl, color=BLUE, fontweight="bold")
            text(W - 2.97, y - 0.07, "\n".join(lines), va="top")
            y -= 0.32 + 0.16 * len(lines)
    text(W - m, m, f"© {datetime.date.today().year} CitiBIM Nigeria Limited", 8, "#666666", ha="right")
    out = io.BytesIO()
    fig.savefig(out, format=fmt, dpi=dpi); plt.close(fig)
    return out.getvalue(), warnings, classes
