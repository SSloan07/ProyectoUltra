"""Compila solo la geometría vestida del reparto desde las fuentes CC0 de MakeHuman.

Uso y URLs de las fuentes en godot/README.md. Este paso de autoría necesita NumPy.
La oficina y la exportación web usan directamente los recursos de godot/cast.
"""

import json
import os
import subprocess
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

import numpy as np

SOURCE = Path(sys.argv[1]).resolve()
ASSETS = ZipFile(SOURCE / "mh.zip")
PROJECT = Path(__file__).resolve().parents[1] / "godot"
BONES = ["root", "spine", "neck", "head"]
for side in ("l", "r"):
    BONES.extend(side + "-" + part for part in (
        "shoulder", "elbow", "hand", "upper-leg", "knee", "ankle",
    ))


def obj(text):
    vertices, uv, groups = [], [], defaultdict(list)
    group = "primary"
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "v":
            vertices.append([float(x) for x in parts[1:]])
        elif parts[0] == "vt":
            uv.append([float(parts[1]), 1 - float(parts[2])])
        elif parts[0] == "g":
            group = parts[1]
        elif parts[0] == "f":
            groups[group].append([[int(i) - 1 for i in p.split("/")[:2]] for p in parts[1:]])
    return np.array(vertices), np.array(uv), {k: np.array(v) for k, v in groups.items()}


BASE, UV, GROUPS = obj((SOURCE / "faces/base.obj").read_text())
BODY = GROUPS["body"]


def joint(vertices, name):
    return vertices[np.unique(GROUPS["joint-" + name][:, :, 0])].mean(0)


@lru_cache(maxsize=None)
def target(name):
    delta = np.zeros_like(BASE)
    values = np.loadtxt(SOURCE / "faces" / (name + ".target.gz"))
    delta[values[:, 0].astype(int)] = values[:, 1:]
    return delta


def bones(name):
    side = name[-1].lower() + "-"
    for prefix, part in (
        ("upperarm", "shoulder"), ("lowerarm", "elbow"),
        ("wrist", "hand"), ("finger", "hand"), ("metacarpal", "hand"),
        ("upperleg", "upper-leg"), ("lowerleg", "knee"),
        ("foot", "ankle"), ("toe", "ankle"),
    ):
        if name.startswith(prefix):
            return side + part
    if name.startswith(("pelvis", "root", "spine05")):
        return "root"
    if name.startswith(("clavicle", "spine", "breast")):
        return "spine"
    return "neck" if name.startswith("neck") else "head"


def skinning():
    result = np.zeros((len(BASE), len(BONES)))
    weights = json.loads((SOURCE / "faces/weights.default.json").read_text())["weights"]
    for name, rows in weights.items():
        values = np.array(rows)
        if len(values):
            result[values[:, 0].astype(int), BONES.index(bones(name))] += values[:, 1]
    return result


WEIGHTS = skinning()


def file(folder, ext):
    return next(path for path in ASSETS.namelist() if path.startswith(folder + "/") and path.endswith(ext))


@lru_cache(maxsize=None)
def accessory(folder):
    """Los .mhclo sitúan cada vértice con coordenadas baricéntricas y un offset."""
    _, uv, groups = obj(ASSETS.read(file(folder, ".obj")).decode())
    mapping, scales = [], {}
    reading = False
    for line in ASSETS.read(file(folder, ".mhclo")).decode().splitlines():
        parts = line.split()
        if not parts or line.startswith("#"):
            continue
        if parts[0].endswith("_scale"):
            scales[parts[0][0]] = (int(parts[1]), int(parts[2]), float(parts[3]))
        if reading:
            if parts[0] == "material":
                continue
            if not parts[0].isdigit():
                break
            mapping.append([float(x) for x in parts] if len(parts) > 1 else
                           [float(parts[0]), 0, 0, 1, 0, 0, 0, 0, 0])
        if parts[0] == "verts":
            reading = True
    a = np.asarray(mapping)
    return uv, np.concatenate(list(groups.values())), a[:, :3].astype(int), a[:, 3:6], a[:, 6:], scales


def fit(folder, vertices):
    uv, faces, ids, w, offset, scales = accessory(folder)
    scale = np.ones(3)
    for i, axis in enumerate("xyz"):
        if axis in scales:
            a, b, length = scales[axis]
            scale[i] = abs(vertices[a, i] - vertices[b, i]) / length
    points = (vertices[ids] * w[:, :, None]).sum(1) + offset * scale
    weights = (WEIGHTS[ids] * w[:, :, None]).sum(1)
    return points, uv, faces, weights


def normals(positions, triangles):
    v = positions[triangles]
    normal = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    result = np.zeros_like(positions)
    for i in range(3):
        np.add.at(result, triangles[:, i], normal)
    return result / np.maximum(1.e-10, np.linalg.norm(result, axis=1, keepdims=True))


def surface(title, points, uv, faces, weights, *, shapes=()):
    pairs, inverse = np.unique(faces.reshape(-1, 2), axis=0, return_inverse=True)
    vertex, tex = pairs.T
    # Los .obj vienen con el sentido contrario al de Godot.
    triangles = inverse.reshape(-1, 4)[:, [0, 2, 1, 0, 3, 2]].reshape(-1, 3)
    raw = vertex[triangles[:, ::-1]]
    w = weights[vertex].clip(0, 1)
    links = np.argsort(-w, axis=1)[:, :4]
    w = np.take_along_axis(w, links, axis=1)
    if np.any(w.sum(1) < .01):
        raise ValueError("Vértice sin esqueleto en " + title)
    w /= w.sum(1)[:, None]
    data = [points[vertex], normals(points, raw)[vertex], uv[tex], links.astype("i4"), w,
            triangles.astype("i4")]
    for shape in shapes:
        data.extend(((points + shape)[vertex], normals(points + shape, raw)[vertex]))
    return title, len(vertex), triangles.size, data


def tailor(female, body, suit):
    """Alargar la falda por debajo de las rodillas. Recortar al puño y al cuello."""
    points, _, _, _ = suit
    hips = joint(body, "l-upper-leg")[1]
    knee = joint(body, "l-knee")[1]
    if female:
        t = np.clip((hips - points[:, 1]) / (hips - points[:, 1].min()), 0, 1)
        points[:, 1] -= t * (points[:, 1].min() - knee + .10)
        points[:, 0] *= 1 + .10 * t
        # El dobladillo cae desde las rodillas al sentarse. Compartir el peso a
        # lo ancho de la tela evita una punta rígida entre ambas piernas.
        w = suit[3]
        leg = points[:, 1] < hips
        t = np.clip((hips - points[:, 1]) / .10, 0, 1)
        k = np.clip((knee + .04 - points[:, 1]) / .125, 0, 1)
        side = np.clip(.5 + points[:, 0] * 3.1, 0, 1)
        w[leg] *= (1-t[leg, None])
        for part, factor in (("l", side), ("r", 1-side)):
            w[:, BONES.index(part+"-upper-leg")] += t * (1-k) * factor
            w[:, BONES.index(part+"-knee")] += t * k * factor
    mid = body[BODY[:, :, 0]].mean(1)
    head = mid[:, 1] > joint(body, "neck")[1] - .063
    wrist = joint(body, "l-hand")
    elbow = joint(body, "l-elbow")
    axis = (wrist - elbow) / np.linalg.norm(wrist - elbow)
    mid[:, 0] = abs(mid[:, 0])
    hand = ((mid - wrist) @ axis > -.053) & (mid[:, 0] > .3)
    return BODY[head], BODY[hand]


# Cada fila combina morfologías adultas y un peinado. Se reutilizan los materiales.
MODELS = [
    ("male", .64, .05, .02, "short04", "middleage_caucasian_male"),
    ("female", .19, .05, .07, "bob01", "young_caucasian_female"),
    ("male", .37, .84, .04, "short01", "young_african_male"),
    ("female", .35, .86, .01, "afro01", "young_african_female"),
    ("male", .27, .22, .03, "short01", "young_caucasian_male"),
    ("female", .61, .10, .12, "bob02", "middleage_caucasian_female"),
    ("male", .19, .03, .87, "short04", "young_asian_male"),
    ("female", .21, .04, .78, "short03", "young_asian_female"),
    ("male", .13, .12, .15, "short02", "young_caucasian_male"),
    ("female", .44, .48, .21, "bob01", "young_caucasian_female"),
]


def actor(stream, index):
    sex, age, dark, east, hair, complexion = MODELS[index]
    female = sex == "female"
    vertices = BASE.copy()
    for variant, factor in (("african", dark), ("asian", east), ("caucasian", 1 - dark - east)):
        for year, value in (("old", age), ("young", 1 - age)):
            vertices += factor * value * target(f"{variant}-{sex}-{year}")
    vertices -= joint(vertices, "ground")
    vertices *= .1
    vertices += target("mouth-corner-puller") * .023
    vertices += (target("eyebrows-left-inner-up") + target("eyebrows-right-inner-up")) * .044
    # Los offsets de la ropa se calculan proporcionalmente al cuerpo en metros.
    suit = fit(f"clothes/{sex}_elegantsuit01", vertices)
    head, hands = tailor(female, vertices, suit)
    pivot = (joint(vertices, "l-upper-leg") + joint(vertices, "r-upper-leg")) * .5
    joints = [pivot, pivot + [0, .09, 0]] + [joint(vertices, k) for k in BONES[2:]]
    joints.extend(joint(vertices, part) for part in ("l-eye", "r-eye", "jaw", "l-finger-3-4", "r-finger-3-4"))
    blink = (target("eye-left-closure") + target("eye-right-closure")) * .1
    speak = target("mouth-open") * .1
    smile = target("mouth-corner-puller") * .050
    # Empaquetar las islas UV de la cabeza y el cuello en un único mapa.
    face_uv = UV.copy()
    neck = (UV[:, 0] < .63) & (UV[:, 0] > .2)
    face_uv[UV[:, 0] <= .2] = [.87, .475]
    face_uv -= [.6328125, .171875]
    face_uv[neck] = UV[neck] - [.1953125, .015625] + [0, .828125]
    face_uv /= [.3671875, 1.078125]
    parts = [surface("face", vertices, face_uv, head, WEIGHTS, shapes=[blink, speak, smile]),
             surface("hands", vertices, UV, hands, WEIGHTS),
             surface("blouse" if female else "suit", *suit)]
    if female:
        mid = vertices[BODY[:, :, 0]].mean(axis=1)
        legs = (mid[:, 1] < joint(vertices, "l-knee")[1] - .01) & (mid[:, 1] > .115)
        legs &= abs(mid[:, 0]) < .33
        parts.append(surface("hose", vertices, UV, BODY[legs], WEIGHTS))
    parts.append(surface("boots", *fit("clothes/shoes03" if female else "clothes/shoes04", vertices)))
    brow = "eyebrows/eyebrow006" if female else "eyebrows/eyebrow001"
    for tag, path in (("eyes", "eyes/high-poly"), ("brows", brow),
                      (hair, "hair/" + hair), ("hat", "clothes/fedora01")):
        p, uv, faces, w = fit(path, vertices)
        w[:] = 0
        w[:, BONES.index("head")] = 1
        if tag == "hat":
            p[:, 1] += .019
            p[:, 0] *= 1.12
            p[:, 2] += .011
        if tag in ("bob01", "bob02", "short03"):
            eye = joint(vertices, "l-eye")
            fringe = np.clip((p[:, 2] - eye[2] + .045) / .062, 0, 1)
            fringe *= np.clip((eye[1] + .096 - p[:, 1]) / .115, 0, 1)
            fringe *= np.clip(1 - (p[:, 0] / .10) ** 2, 0, 1)
            p[:, 0] -= (.065 if tag == "bob01" else .039) * fringe
            p[:, 1] += (.061 if tag == "bob01" else .046) * fringe
        if tag == "short01":
            eye = joint(vertices, "l-eye")
            excess = np.clip((p[:, 1] - eye[1] - .025) * 14, 0, 1)
            p[:, 2] -= .018 * excess
        parts.append(surface(tag, p, uv, faces, w))
    meta = dict(joints=np.asarray(joints).round(6).tolist(), skin=complexion,
                parts=[(tag, n, m) for tag, n, m, _ in parts])
    stream.write((json.dumps(meta) + "\n").encode())
    for *_, arrays in parts:
        for buf in arrays:
            buf.astype("<i4" if buf.dtype.kind == "i" else "<f4").tofile(stream)


if __name__ == "__main__":
    with (SOURCE / "actors.buffer").open("wb") as stream:
        for index in range(len(MODELS)):
            actor(stream, index)
    subprocess.run([os.environ.get("GODOT", "godot"), "--headless", "--path", PROJECT,
                    "--script", Path(__file__).with_name("bake_cast.gd").resolve(), "--", SOURCE],
                   check=True, timeout=180)
