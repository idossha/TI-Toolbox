"""The Montage explorer's numbers (docs/assets/js/explorer/field.js) are the toolbox's.

Two sources, neither of them field.js: the published files, unpacked here and scored with ``tit.calc``
at every voxel of the brain; and ``tests/site_explorer/<head>.json``, which ``dev/build_site_explorer.py`` computes with
``tit.calc`` from the leadfield before anything is packed, so a fault in the packing shows. The places
of the electrodes are held to the 10-10 system's own names (odd is left, even is right, z the midline).

Needs node. How far the grid is from the head's mesh needs the leadfield, so the build script measures
it (its "accuracy").
"""

import base64
import gzip
import itertools
import json
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
import zlib
from fnmatch import fnmatch
from pathlib import Path

import numpy as np
import pytest

from tit.calc import envelope_max

ROOT = Path(__file__).resolve().parents[1]
ASSETS = next(p for p in (ROOT / "docs/assets", ROOT / "site/assets") if (p / "js/explorer/field.js").is_file())
LIST = ASSETS / "explorer/heads.json"  # the heads are in a repository of their own (docs/README.md)
if not LIST.is_file():
    pytest.skip(f"the Montage explorer's heads are not here: {LIST}", allow_module_level=True)
HEADS = [h["id"] for h in json.loads(LIST.read_text())]

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed"),
]

RUN = """
import { readFileSync, writeFileSync } from 'node:fs';
let broken = null;
globalThis.fetch = async (url) => url.endsWith(broken) ? new Response('', { status: 503 }) : new Response(readFileSync(url));
const { openField } = await import(process.argv[1]);
const field = await openField(process.argv[2]);
const { jobs, points: known, nerve } = JSON.parse(readFileSync(process.argv[3]));
const points = known.map((mm) => field.fromMni(mm));
const out = { errors: {} };
const fails = async (name, f) => { try { await f(); } catch (e) { out.errors[name] = e.message; } };
const one = { pairs: [{ plus: 'Fz', minus: 'Oz', mA: 1 }, { plus: 'C3', minus: 'C4', mA: 1 }], quantity: 'ti_max' };
out.early = field.at([0, 0, 0]);
await fails('unloaded', () => field.compute(one));
await fails('unknown', () => field.load('../manifest'));
broken = 'Fz.bin';
await fails('download', () => field.load('Fz'));
broken = null;
await field.load('Fz');
out.results = [];
const values = [];
for (const job of jobs) {
  await Promise.all(job.pairs.flatMap((p) => [field.load(p.plus), field.load(p.minus)]));
  const got = field.compute(job);
  values.push(Buffer.from(got.values.buffer));
  out.results.push({ max: got.max, p999: got.p999, points: (job.points ?? []).map((mm) => field.at(mm)) });
}
out.points = points.map((mm) => field.at(mm));
out.mni = jobs.flatMap((j) => j.points ?? []).map((mm) => [field.toMni(mm), field.fromMni(field.toMni(mm))]);
await fails('atlas unknown', () => field.loadAtlas('nowhere'));
await fails('atlas unloaded', () => field.regionStats('cortex', 1));
broken = '.nii.gz';
await fails('atlas download', () => field.loadAtlas('cortex'));
broken = null;
await Promise.all(field.manifest.atlases.map((a) => field.loadAtlas(a.id)));
await fails('region unknown', () => field.regionStats('cortex', 999));
const ids = field.manifest.atlases.flatMap((a) => a.regions.map((r) => [a.id, r.id]));
out.stats = jobs.slice(0, 5).map((job) => {
  field.compute(job);
  return ids.map(([atlas, id]) => ({ atlas, id, ...field.regionStats(atlas, id) }));
});
out.named = points.map((mm) => Object.fromEntries(field.manifest.atlases.map((a) => [
  a.id, a.regions.find((r) => r.id === field.regionAt(mm, a.id))?.name ?? null])));
out.volumes = field.manifest.atlases.map((a) => {
  const { dims, affine, data } = field.atlasVolume(a.id);
  const listed = new Set([0, ...a.regions.map((r) => r.id)]);
  return { dims, affine, size: data.length, stray: data.filter((v) => !listed.has(v)).length };
});
out.nerve = nerve.map((mm) => field.manifest.atlases.map((a) => field.regionAt(mm, a.id)));
writeFileSync(process.argv[3] + '.f4', Buffer.concat(values));
console.log(JSON.stringify(out));
"""


def read_bin(path: Path) -> tuple[dict, dict]:
    raw = zlib.decompress(path.read_bytes(), -15)
    size = int.from_bytes(raw[:4], "little")
    head = json.loads(raw[4 : 4 + size])
    return head, {
        k: np.frombuffer(raw, a["type"], int(np.prod(a["shape"])), 4 + size + a["at"]).reshape(a["shape"])
        for k, a in head["arrays"].items()
    }


@pytest.fixture(scope="module", params=HEADS)
def data(request):
    """The folder of one head: every test runs on each."""
    return ASSETS / "explorer" / request.param


@pytest.fixture(scope="module")
def manifest(data):
    return json.loads((data / "manifest.json").read_text())


@pytest.fixture(scope="module")
def expected(data):
    """Everything the build script computed if it ran here, else what is committed of it, which for MNI152 is less."""
    full, some = (ROOT / "tests/site_explorer" / f"{data.name}{end}.json" for end in (".full", ""))
    return json.loads((full if full.is_file() else some).read_text())


@pytest.fixture(scope="module")
def jobs(manifest, expected):
    """The montages of the build script, then random ones, with each turned around and doubled."""
    out = [
        {"pairs": m["pairs"], "quantity": "ti_max", "points": [p["mm"] for p in m["points"]]}
        for m in expected["montages"].values()
    ]
    rng = np.random.default_rng(3)
    names = [e["name"] for e in manifest["electrodes"]]
    for i in range(6):
        a, b, c, d = rng.choice(names, 4, replace=False).tolist()
        if i == 0:
            b = manifest["reference"]
        pairs = [{"plus": a, "minus": b, "mA": 1.3}, {"plus": c, "minus": d, "mA": 0.6}]
        turned = [{"plus": b, "minus": a, "mA": 1.3}, pairs[1]]
        doubled = [{**p, "mA": 2 * p["mA"]} for p in pairs]
        out += [{"pairs": p, "quantity": "ti_max"} for p in (pairs, turned, doubled)]
        out += [{"pairs": pairs, "quantity": q} for q in ("pair1", "pair2")]
    return out


# Textbook places in MNI millimetres: the hand area of the left central sulcus, each thalamus, the calcarine
# cortex, the right cerebellum, and a point in front of the head. (authored)
PLACES = {
    (-38, -24, 56): "Left (Pre|Post)central Gyrus",
    (-10, -19, 8): "Left Thalamus",
    (10, -19, 8): "Right Thalamus",
    (12, -88, 4): "Right (Intracalcarine Cortex|Occipital Pole|Lingual Gyrus)",
    (28, -62, -34): "Right Cerebellum .*",
    # Along the optic nerves, from the chiasm to behind the eyes, as the T1 shows them.
    (-9, 14, -28): "Optic nerve",
    (15, 22, -29): "Optic nerve",
    (-22, 34, -34): "Optic nerve",
    (0, 3, -31): None,  # the pituitary
    (0, 95, 0): None,
    (900, 0, 0): None,
}


# The same places in one person, by FreeSurfer's names or Harvard-Oxford's.
PERSON = {
    (-38, -24, 56): "Left (pre|post)central gyrus",
    (-10, -19, 8): "Left thalamus",
    (10, -19, 8): "Right thalamus",
    (-28, -22, -14): "Left hippocampus",
    (28, -22, -14): "Right hippocampus",
    (28, -62, -34): "Right cerebell.*",
    (0, 95, 0): None,
    (900, 0, 0): None,
}


# In Colin27 the first place is a voxel that is mostly white matter, close under both gyri.
COLIN = {**PERSON, (-38, -24, 56): "Left ((pre|post)central gyrus|white matter)"}


@pytest.fixture(scope="module")
def places(manifest):
    return {"MNI152": PLACES, "Colin27": COLIN}.get(manifest["head"], PERSON)


def nerve_points(data: Path) -> list[list[float]]:
    """The centre of every voxel the files mark as optic nerve."""
    grid = json.loads((data / "manifest.json").read_text())
    z, y, x = np.nonzero(read_bin(data / "brain.bin")[1]["brain"].reshape(grid["dims"][::-1]) == 2)
    return (np.column_stack([x, y, z]) * 2 + np.array(grid["affine"])[:3, 3]).tolist()


@pytest.fixture(scope="module")
def page(data, jobs, places, tmp_path_factory):
    work = tmp_path_factory.mktemp("explorer") / "jobs.json"
    work.write_text(json.dumps({"jobs": jobs, "points": list(places), "nerve": nerve_points(data)}))
    command = [
        "node",
        "--input-type=module",
        "-e",
        RUN,
        (ASSETS / "js/explorer/field.js").as_uri(),
        str(data),
        str(work),
    ]
    done = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    values = np.fromfile(f"{work}.f4", "<f4").reshape(len(jobs), -1)
    return out, values


@pytest.fixture(scope="module")
def published(data):
    """Every electrode's field in V/m per mA, unpacked from its file as the build script documents it."""
    out = {}
    for path in (data / "electrodes").iterdir():
        head, data = read_bin(path)
        q = (data["field"].astype(float).T - 128) / 127
        out[head["name"]] = q * np.abs(q) * head["peak"]
    return out


def test_every_voxel_is_tit_calcs(data, jobs, page, published):
    out, values = page
    brain = read_bin(data / "brain.bin")[1]["brain"]
    inside = brain > 0
    proper = brain[inside] == 1  # without the optic nerves
    assert len(jobs) > 20
    for job, got, result in zip(jobs, values, out["results"]):
        e = [p["mA"] * (published[p["plus"]] - published[p["minus"]]) for p in job["pairs"]]
        size = {"pair1": 0, "pair2": 1}
        q = job["quantity"]
        want = envelope_max(e) if q == "ti_max" else np.linalg.norm(e[size[q]], axis=1)
        np.testing.assert_allclose(got[inside], want, rtol=2e-5, atol=1e-6)  # the page works in float32
        assert not got[~inside].any()
        want = want[proper]
        assert result["max"] == pytest.approx(want.max(), rel=1e-5)
        assert result["p999"] == pytest.approx(np.sort(want)[int(0.999 * (len(want) - 1))], rel=1e-5)


def test_the_brain_has_no_pinholes(data, manifest):
    """Voxels smaller than an element once stayed empty, 2 % of the brain; what is left is fluid."""
    brain = read_bin(data / "brain.bin")[1]["brain"].reshape(manifest["dims"][::-1]) > 0
    faces = sum(np.roll(brain, step, axis).astype(int) for axis in range(3) for step in (1, -1))
    assert brain.sum() > 150_000
    assert ((faces == 6) & ~brain).sum() < 0.002 * brain.sum()


def test_the_brain_is_one_piece(data, manifest, real_scipy):
    ndimage = pytest.importorskip("scipy.ndimage")
    brain = read_bin(data / "brain.bin")[1]["brain"].reshape(manifest["dims"][::-1]) > 0
    assert ndimage.label(brain)[1] == 1


def test_the_optic_nerves_are_apart(data, page, manifest):
    """They run from the chiasm to both eyes, have values, and belong to no region of any atlas."""
    x, y, _ = np.array(nerve_points(data)).T
    assert 150 < len(x) < 500
    grid = np.pad(read_bin(data / "brain.bin")[1]["brain"].reshape(manifest["dims"][::-1]), 1)
    around = sum(np.roll(grid == 2, step, (0, 1, 2)) for step in np.ndindex(3, 3, 3)) > 0  # 0 to 2, so moved back by 1
    around = np.roll(around, (-1, -1, -1), (0, 1, 2))[1:-1, 1:-1, 1:-1].ravel() & (grid[1:-1, 1:-1, 1:-1].ravel() == 1)
    rim = around & (read_bin(data / "regions.bin")[1]["region"] == 0)
    brain = grid[1:-1, 1:-1, 1:-1].ravel() == 1
    # Voxels that the nerves only touch once held the brain's maximum, up to 2.7 times too high.
    assert around.sum() > 20 and all(v[rim].max() < 1.25 * v[brain & ~rim].max() for v in page[1])
    for side in (-1, 1):
        far = side * x > 3
        assert y[far].max() - y[far].min() > 30  # mm
        if manifest["space"].startswith("MNI"):
            assert y[far].min() < 12 and y[far].max() > 42
        assert np.corrcoef(y[far], side * x[far])[0, 1] > 0.9  # outwards on the way to the eye
    brain, weights = (read_bin(data / f"{name}.bin")[1] for name in ("brain", "weights"))
    nerve = brain["brain"] == manifest["nerves"]["brain"]
    assert not weights["brain"][nerve].any() and not weights["grey"][nerve].any()
    assert not np.any([ids for ids in page[0]["nerve"] if any(ids)])


def test_a_regions_mean_and_focality_are_ex_searchs(page, manifest, expected):
    """Against ``tit``'s own engine on the full mesh, which knows neither the grid nor the packing."""
    assert len(page[0]["stats"]) > len(expected["montages"])
    for want, got in zip(expected["montages"].values(), page[0]["stats"]):
        known = {(r[0], r[1]) for r in want["regions"]}
        got = [g for g in got if (g["atlas"], g["id"]) in known]
        assert [[g["atlas"], g["id"]] for g in got] == [r[:2] for r in want["regions"]]
        assert len(got) >= 12
        # A person's cortex is thinner than an average's, so 2 mm voxels mix more of its neighbours in: 2 %, not 0.5.
        for i, key in ((2, "mean"), (3, "focality")):
            off = np.abs([g[key] / r[i] - 1 for g, r in zip(got, want["regions"])])
            assert np.median(off) < 0.03 and off.max() < 0.08, (key, off.max())
        assert got[0]["gmMean"] == pytest.approx(want["gmMean"], rel=0.03)
        assert min(g["volume"] for g in got) >= 299
    for row in expected["accuracy"].get("regions", []):  # not in what is committed for MNI152
        assert row["mean"]["worst"] < 0.1


def test_regions_are_where_the_atlases_have_them(data, page, places, manifest):
    named = dict(zip(places, page[0]["named"]))
    thalamus = {k: v for k, v in named[(-10, -19, 8)].items() if v}
    assert list(thalamus) == ["subcortex"] and thalamus["subcortex"].lower() == "left thalamus"
    assert re.fullmatch(places[(28, -62, -34)], named[(28, -62, -34)]["cerebellum"], re.IGNORECASE)
    assert re.fullmatch("left (pre|post)central gyrus", named[(-38, -24, 56)]["cortex"].lower())
    for atlas, volume in zip(manifest["atlases"], page[0]["volumes"]):
        assert volume["size"] == np.prod(volume["dims"]) and volume["stray"] == 0
        assert (data / atlas["file"]).is_file() and atlas["licence"]
        names = [r["name"] for r in atlas["regions"]]
        assert len(set(names)) == len(names) and not any("_" in n for n in names), names


def test_polarity_and_current(jobs, page, expected):
    _, values = page
    values = values[len(expected["montages"]) :].reshape(6, 5, -1)
    for plain, turned, doubled, *_ in values:
        np.testing.assert_allclose(turned, plain, rtol=2e-5, atol=1e-6)
        np.testing.assert_allclose(doubled, 2 * plain, rtol=2e-5, atol=1e-6)


def test_the_leadfields_own_values(expected, page):
    """What tit.calc gives before packing. 8 bits cost at most 2 % of the scale's top, or of the value where that is
    larger: in the optic nerves, which the scale leaves out, it is up to 6 times that top."""
    out, _ = page
    for want, got in zip(expected["montages"].values(), out["results"]):
        near = 0.02 * want["p999"]
        assert got["p999"] == pytest.approx(want["p999"], rel=0.01)
        assert got["max"] == pytest.approx(want["max"], rel=0.03)
        assert len(want["points"]) == len(got["points"]) > 3
        for a, b in zip(want["points"], got["points"]):
            assert b["region"] == a.get("region", b["region"])
            for key in ("tiMax", "e1", "e2"):
                assert b[key] == pytest.approx(a[key], abs=near, rel=0.02), (a, key)


def test_places_in_mni_space(page, expected):
    """Against SimNIBS's own transform of the head model, and back."""
    points = [p for m in expected["montages"].values() for p in m["points"]]
    there, back = np.array(page[0]["mni"]).swapaxes(0, 1)
    assert len(there) == len(points) > 9
    away = np.linalg.norm(there - [p["mni"] for p in points], axis=1)
    assert np.median(away) < 0.2 and away.max() < 1.2  # read between points 5 mm apart
    np.testing.assert_allclose(back, [p["mm"] for p in points], atol=0.01)


def test_regions_at_known_places(page, places):
    for (mm, name), got in zip(places.items(), page[0]["points"]):
        if name is None:
            assert got is None, mm
        else:
            assert got and re.fullmatch(name, got["region"] or "", re.IGNORECASE), (mm, got)


def test_what_cannot_be_computed_says_so(page):
    out, _ = page
    assert out["early"] is None
    assert out["errors"]["unloaded"] == "electrode not loaded: Fz"
    assert "no such electrode" in out["errors"]["unknown"]
    assert "503" in out["errors"]["download"]  # and the load after it worked
    assert out["errors"]["atlas unknown"] == "no such atlas: nowhere"
    assert out["errors"]["atlas unloaded"] == "atlas not loaded: cortex"
    assert "503" in out["errors"]["atlas download"]
    assert out["errors"]["region unknown"] == "no such region: cortex 999"


def read_nifti(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """A volume of 1 mm voxels as z, y, x, each axis rising, and the position of its first voxel in mm."""
    raw = gzip.decompress(path.read_bytes())
    dims = np.frombuffer(raw, "<i2", 3, 42)
    affine = np.frombuffer(raw, "<f4", 12, 280).reshape(3, 4)
    axis = np.abs(affine[:, :3]).argmax(1)  # the stored axis that runs along x, y and z
    volume = np.frombuffer(raw, "u1", int(np.prod(dims)), 352).reshape(dims[::-1]).T.transpose(axis)
    step = affine[range(3), axis]
    assert (np.abs(step) == 1).all()
    first = affine[:, 3] + np.where(step < 0, step * (np.array(volume.shape) - 1), 0)
    return volume[tuple(slice(None, None, int(k)) for k in step)].T, first


def skin_points(data: Path) -> np.ndarray:
    """Points on skin.gii, in mm, less than 1 mm apart: on all of its triangles, however large they are."""
    arrays = [
        zlib.decompress(base64.b64decode(a.text))
        for a in ET.parse(data / "skin.gii").getroot().iterfind("DataArray/Data")
    ]
    a, b, c = (
        np.frombuffer(arrays[0], "<f4").reshape(-1, 3)[np.frombuffer(arrays[1], "<i4").reshape(-1, 3)].swapaxes(0, 1)
    )
    n = int(np.ceil(np.linalg.norm([b - a, c - b, a - c], axis=2).max()))
    return np.concatenate([a + (b - a) * i / n + (c - a) * j / n for i in range(n + 1) for j in range(n + 1 - i)])


def test_the_electrodes_stand_on_the_skin(data, manifest, real_scipy):
    """The skin is simplified for the page; the places are the leadfield's, on the head's own mesh."""
    cKDTree = pytest.importorskip("scipy.spatial").cKDTree
    away, _ = cKDTree(skin_points(data)).query([e["position"] for e in manifest["electrodes"]])
    assert away.max() < 0.6  # half the points' spacing; the surface itself is within 0.1 mm


def test_the_t1_is_black_outside_the_head(data, manifest, real_scipy):
    """Against the site's own copy of the template and the skin of the head's mesh, not the volume the script used."""
    ndimage = pytest.importorskip("scipy.ndimage")
    beyond = ((10, 0), (0, 12), (0, 0))  # the neck and the nose stand out of the template's box
    copy = "mni152_t1_1mm.nii.gz" if manifest["head"] == "MNI152" else f"{manifest['head']}_t1.nii.gz"
    if not (ASSETS / "atlas" / copy).is_file():
        pytest.skip("the site has no other copy of this scan to compare with")
    (ours, first), (whole, same) = (read_nifti(p) for p in (data / "t1.nii.gz", ASSETS / "atlas" / copy))
    np.testing.assert_allclose(first, same, atol=1e-3)
    ours, whole = (np.pad(v, beyond) for v in (ours, whole))
    assert struct.unpack_from("<f", gzip.decompress((data / "t1.nii.gz").read_bytes()), 112)[0] == pytest.approx(
        1 / 255
    )
    assert ours.max() == 255 and len(np.unique(ours)) > 200  # a scan for a viewer, not an atlas of 32 labels
    ours = ours.astype(float) * 31 / 255  # the site's copy has 32 levels, so half of one is its rounding
    x, y, z = np.rint(skin_points(data) - first + (0, 0, 10)).astype(int).T
    keep = ((np.array([z, y, x]) >= 0) & (np.array([z, y, x]) < np.array(ours.shape)[:, None])).all(0)
    skin = np.zeros(ours.shape, bool)
    skin[z[keep], y[keep], x[keep]] = True
    away = ndimage.distance_transform_edt(~skin)
    parts, _ = ndimage.label(away > 3)  # wider than the gaps between the skin's points
    outside = parts == parts[-1, 0, 0]
    # A scan can go on below the neck where the model ends: from 25 mm above that end.
    low = max(10, z.min() + 25)
    ours, whole, away, outside = (a[low:, :-12] for a in (ours, whole, away, outside))
    assert 0.2 < outside.mean() < 0.6
    if manifest["head"] == "MNI152":
        assert (whole[outside & (away > 15)] > 0).mean() > 0.5  # the noise this is about
    assert not ours[outside & (away > 15)].any()
    assert np.count_nonzero(ours[outside & (away > 6)]) < 8000  # the ears, which are larger than the model's
    head = ~outside & ((away > 3) | (away <= 1))  # all but the 3 mm at the skin, where it may fade
    np.testing.assert_allclose(ours[head], whole[head], atol=0.57)
    scalp = outside & (whole >= 8) & (away <= 9)  # further out: a bright spot beside an ear
    np.testing.assert_allclose(ours[scalp], whole[scalp], atol=0.57)


def test_the_skin_keeps_the_whole_head(data, manifest, real_scipy):
    """The page blanks the scan beyond the first and the last skin on every line along x and y, so a hole in the skin
    takes a band out of the head. Colin27's had two, by the ears."""
    cKDTree = pytest.importorskip("scipy.spatial").cKDTree
    scan, first = read_nifti(data / "t1.nii.gz")
    skin = skin_points(data)
    at = np.rint(skin - first).astype(int)[:, ::-1]
    at = at[((at >= 0) & (at < scan.shape)).all(1)]
    beyond = np.zeros(scan.shape, bool)
    for along, i in ((1, np.arange(scan.shape[1])[:, None]), (2, np.arange(scan.shape[2]))):
        lines = [a for a in range(3) if a != along]
        low, high = np.full((2, *(scan.shape[a] for a in lines)), 999)
        high = -high
        np.minimum.at(low, tuple(at[:, lines].T), at[:, along])
        np.maximum.at(high, tuple(at[:, lines].T), at[:, along])
        beyond |= (i < np.expand_dims(low, along)) | (i > np.expand_dims(high, along))
    # The neck of the scan may go on where the model has ended: ernie's by up to 25 mm.
    end = max(0, int(np.ceil(skin[:, 2].min() - first[2])))
    lost = np.argwhere(beyond[end:] & (scan[end:] > 45))[:, ::-1] + (0, 0, end) + first
    assert len(lost) > 100  # the ears, which are larger than the model's
    away, _ = cKDTree(skin).query(lost)
    assert away.max() < 15
    z, y, x = np.nonzero(read_bin(data / "brain.bin")[1]["brain"].reshape(manifest["dims"][::-1]))
    x, y, z = np.floor(np.column_stack([x, y, z]) * 2 + np.array(manifest["affine"])[:3, 3] - first).astype(int).T
    inside = ((0 <= z) & (z < scan.shape[0]) & (0 <= y) & (y < scan.shape[1])) & ((0 <= x) & (x < scan.shape[2]))
    assert inside.mean() > 0.95
    assert np.count_nonzero(beyond[z[inside], y[inside], x[inside]]) < 10  # ernie's cord, at its cut end


def test_nothing_lies_above_the_head(data, real_scipy):
    """Colin27's scan has a marker there. In the upper 40 mm, what is topmost in the scan is at the skin."""
    cKDTree = pytest.importorskip("scipy.spatial").cKDTree
    scan, first = read_nifti(data / "t1.nii.gz")
    skin = skin_points(data)
    z = scan.shape[0] - 1 - (scan[::-1] > 0).argmax(0)  # of each column, its highest voxel
    y, x = np.nonzero((scan > 0).any(0) & (z + first[2] > skin[:, 2].max() - 40))
    assert len(x) > 5000
    away, _ = cKDTree(skin).query(np.column_stack([x, y, z[y, x]]) + first)
    assert away.max() < 6


def test_the_notice_puts_every_file_in_one_group(data):
    """The groups start at the margin with the names of their files, and only the first line says nothing of files."""
    text = (data / "NOTICE").read_text()
    groups = [
        [name.strip() for name in re.sub(r"\n(?! )", " ", block).split("\n  ")[0].split(",")]
        for block in re.split(r"\n\n(?=\S)", text)[1:]
    ]
    files = {str(p.relative_to(data)) for p in data.rglob("*") if p.is_file()} - {"NOTICE"}
    for name in files:
        assert sum(fnmatch(name, pattern) for group in groups for pattern in group) == 1, name
    for pattern in itertools.chain(*groups):
        assert any(fnmatch(name, pattern) for name in files), pattern


def test_the_cap_the_right_way_round(data, manifest):
    electrodes = {e["name"]: e for e in manifest["electrodes"]}
    assert len(electrodes) == 76 and manifest["reference"] in electrodes
    assert {p.stem for p in (data / "electrodes").iterdir()} == set(electrodes)
    for name, e in electrodes.items():
        (x, _, _), (u, v) = e["position"], e["map"]
        assert np.hypot(u, v) <= 1.0001, name
        site = re.fullmatch(r"([A-Za-z]+?)(z|\d+)", name)
        if site[2] == "z":
            assert abs(x) < 4 and abs(u) < 0.03, name
        else:
            side = -1 if int(site[2]) % 2 else 1
            assert side * x > 5 and side * u > 0.05, name
        if site[1] in ("Fp", "AF", "F", "FC"):
            assert v > 0.05, name
        if site[1] in ("CP", "P", "PO", "O", "I"):
            assert v < -0.05, name


CLOUD = """
import { readFileSync } from 'node:fs';
import { Worker as Thread } from 'node:worker_threads';
globalThis.fetch = async (url) => new Response(readFileSync(url));
// A browser's worker, on node's threads.
globalThis.Worker = class {
  constructor(url) {
    this.thread = new Thread(`
      import { parentPort } from 'node:worker_threads';
      globalThis.WorkerGlobalScope = Object;
      globalThis.self = { postMessage: (m, t) => parentPort.postMessage(m, t) };
      const ready = import(${JSON.stringify(url.href)});
      parentPort.on('message', (data) => ready.then(() => self.onmessage({ data })));`, { eval: true, execArgv: ['--input-type=module'] });
    this.thread.on('message', (data) => this.onmessage({ data }));
    this.thread.on('error', (e) => this.onerror(e));
  }
  postMessage(m) { this.thread.postMessage(m); }
  terminate() { this.thread.terminate(); }
};
const [code, base] = process.argv.slice(1);
const { openField } = await import(code + 'explorer/field.js');
const { openCloud } = await import(code + 'explorer/cloud.js');
const { montagesOf, countOf, scorer } = await import(code + 'explorer/cloud-worker.js');
const { montages } = await import(code + 'home/search-worker.js');
const field = await openField(base);
const ids = field.manifest.atlases.flatMap((a) => a.regions.map((r) => [a.id, r.id]));
const out = { off: [], limits: [], ends: [] };

const small = montagesOf(11);
out.order = [Array.from(montages(11)), Array.from({ length: countOf(11) }, (_, m) => [...small(m)]).flat()];

const stats = async (pairs, [atlas, id]) => {
  await Promise.all(pairs.flatMap((p) => [field.load(p.plus), field.load(p.minus)]));
  field.compute({ pairs: pairs.map((p) => ({ ...p, mA: 1 })), quantity: 'ti_max' });
  return field.regionStats(atlas, id);
};
await Promise.all(field.manifest.atlases.map((a) => field.loadAtlas(a.id)));
const cloud = openCloud(field, { workers: 4 });
const inputs = await Promise.all(ids.map((id) => field.loadCloud(...id)));
const n = field.manifest.electrodes.length;
const grey = new Map(); // the same visits for every region
const runs = inputs.map((input) => scorer({ ...input, electrodes: n, grey }));
const scores = runs.map((run) => { const got = []; run(500000, 500040, (...x) => got.push(x)); return got; });
for (let v = 0; v < 40; v++) for (const [k, id] of ids.entries()) {
  const [m, strength, focality] = scores[k][v];
  const want = await stats(cloud.montage(m), id);
  out.off.push([strength / want.mean - 1, focality / want.focality - 1]);
}
// Every montage of some regions, one after another, against the search for the axes and the workers' choices.
const choices = { strongest: (s) => s, mostFocal: (s, f) => f, composite: (s, f) => s * f, composite2: (s, f) => s * s * f };
for (const [k, id] of ids.entries()) {
  if (k % 16) continue;
  const top = { strongest: 0, mostFocal: 0, composite: 0, composite2: 0 };
  let least = Infinity;
  runs[k](0, cloud.count, (m, s, f) => {
    for (const name in choices) top[name] = Math.max(top[name], choices[name](s, f));
    least = Math.min(least, f);
  });
  const found = await cloud.score(...id);
  const again = await field.loadCloud(...id);
  out.ends.push({
    top, least, axes: found.axes, same: JSON.stringify(again.limits) === JSON.stringify(inputs[k].limits),
    got: Object.fromEntries(Object.keys(choices).map((name) => [name, choices[name](found[name].strength, found[name].focality)])),
  });
  for (const key of Object.keys(choices)) {
    const { montage, strength, focality } = found[key];
    const want = await stats(cloud.montage(montage), id);
    out.limits.push([strength / want.mean - 1, focality / want.focality - 1]);
  }
}

let steps = 0;
const dropped = cloud.score(...ids[1]);
const picture = await cloud.score(...ids[0], () => steps++);
out.dropped = await dropped;
out.steps = steps;
const { counts, montages: kept, axes, width, height, done, count, strongest, mostFocal } = picture;
out.picture = { sum: counts.reduce((a, b) => a + b), filled: counts.filter(Boolean).length, axes, width, height, done, count, strongest, mostFocal };
out.cells = [];
for (let i = 0; i < counts.length; i += 1) if (counts[i] && out.cells.length < 60 && i % 7 === 0) {
  const { mean, focality } = await stats(cloud.montage(kept[i]), ids[0]);
  out.cells.push([i % width, Math.floor(i / width), mean, focality]);
}
await cloud.score(ids[0][0], 9999).catch((e) => (out.error = e.message));
cloud.close();
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def cloud(data):
    command = ["node", "--input-type=module", "-e", CLOUD, (ASSETS / "js").as_uri() + "/", str(data)]
    done = subprocess.run(command, capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_cloud_numbers_montages_as_the_home_page_does(cloud):
    theirs, ours = cloud["order"]
    assert len(theirs) == 4 * 3 * 330 and ours == theirs


def test_the_cloud_agrees_with_the_shown_field(cloud, manifest, expected):
    """Its few points against regionStats, which test_a_regions_mean_and_focality_are_ex_searchs holds to the mesh."""
    off, ends = np.abs(cloud["off"]), np.abs(cloud["limits"])
    assert len(off) == 40 * sum(len(a["regions"]) for a in manifest["atlases"]) > 1000
    assert np.median(off) < 0.006 and np.quantile(off, 0.99) < 0.03 and off.max() < 0.1
    # The ends are picked out of 3.8 million for being high, so their errors are too.
    assert np.median(ends) < 0.015 and ends.max() < 0.12
    for row in expected["accuracy"].get("cloud", {}).get("againstMesh", []):  # not in what is committed for MNI152
        assert row["strength"]["p95"] < 0.05 and row["focality"]["p95"] < 0.04, row


def test_the_choices_and_the_axes(cloud):
    """Against all 3.8 million montages, one by one: the choices are the best there are, and what the axes miss is little."""
    assert len(cloud["ends"]) >= 5
    for end in cloud["ends"]:
        assert end["got"] == pytest.approx(end["top"], rel=1e-6)
        assert end["same"]  # the search has no chance in it
        (_, high), (low, top) = end["axes"]["strength"], end["axes"]["focality"]
        assert end["top"]["strongest"] < 1.02 * high and end["top"]["mostFocal"] < 1.05 * top
        assert high < 1.2 * end["top"]["strongest"] and top < 1.3 * end["top"]["mostFocal"]
        assert low < end["least"] + 0.05 * (top - low)


def test_the_cloud_file_holds_no_labels(data, manifest, published):
    """What it has at each point is the electrodes' own files, in the order of the grid; no region is named or told."""
    head, arrays = read_bin(data / "cloud.bin")
    assert set(head) == {"atlases", "peaks", "greyPeak", "arrays"}
    assert set(arrays) == {"voxel", "field", "grey"}
    inside = np.flatnonzero(read_bin(data / "brain.bin")[1]["brain"])
    voxel = arrays["voxel"].astype(int) @ (2**16, 1)
    for start, end in head["atlases"].values():
        assert (np.diff(voxel[start:end]) > 0).all()
    at = np.searchsorted(inside, voxel)
    for electrode, u, peak in zip(manifest["electrodes"], arrays["field"], head["peaks"]):
        q = (u.astype(float) - 128) / 127
        np.testing.assert_allclose(q * np.abs(q) * peak, published[electrode["name"]][at], rtol=1e-6)


def test_the_cloud_is_whole(cloud):
    p = cloud["picture"]
    assert p["sum"] == p["done"] == p["count"] == 3 * 76 * 75 * 74 * 73 // 24
    assert cloud["dropped"] is None and cloud["steps"] > 10 and p["filled"] > 10_000
    assert "no such region" in cloud["error"]
    (x0, x1), (y0, y1) = p["axes"]["strength"], p["axes"]["focality"]
    # The montage a cell names lies there, by the full field: to the cloud's own error, in cells.
    column, row, mean, focality = np.array(cloud["cells"]).T
    assert len(column) == 60
    for at, value, low, high, n in ((column, mean, x0, x1, p["width"]), (row, focality, y0, y1, p["height"])):
        away = np.abs((value - low) / (high - low) * n - at - 0.5)
        assert np.median(away) < 0.5 + 0.01 * np.median(at) and away.max() < 1 + 0.1 * at.max()
