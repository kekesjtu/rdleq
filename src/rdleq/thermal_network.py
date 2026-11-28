"""2DVTN on a binary center-sampled grid."""

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import MatrixRankWarning, spsolve
from warnings import catch_warnings, simplefilter


def _harmonic(first: np.ndarray, last: np.ndarray) -> np.ndarray:
    low, high = np.minimum(first, last), np.maximum(first, last)
    return 2 * low / (1 + low / high)


def _direction(k: np.ndarray, length: float, width: float) -> float:
    ny, nx = k.shape
    nodes = np.arange(k.size).reshape(k.shape)
    # Divide all conductances by the reference thickness and by dy/dx.
    spacing_ratio = (length / nx) / (width / ny)
    gx = _harmonic(k[:, :-1], k[:, 1:])
    gy = _harmonic(k[:-1, :], k[1:, :]) * spacing_ratio**2
    left = np.concatenate((nodes[:, :-1].ravel(), nodes[:-1, :].ravel()))
    right = np.concatenate((nodes[:, 1:].ravel(), nodes[1:, :].ravel()))
    branch = np.concatenate((gx.ravel(), gy.ravel()))

    diagonal = np.bincount(left, weights=branch, minlength=k.size)
    diagonal += np.bincount(right, weights=branch, minlength=k.size)
    cold, hot = nodes[:, 0], nodes[:, -1]
    cold_g, hot_g = 2 * k[:, 0], 2 * k[:, -1]
    diagonal[cold] += cold_g
    diagonal[hot] += hot_g
    rhs = np.zeros(k.size)
    rhs[hot] = hot_g
    points = nodes.ravel()
    matrix = coo_matrix(
        (np.concatenate((-branch, -branch, diagonal)),
         (np.concatenate((left, right, points)), np.concatenate((right, left, points)))),
        shape=(k.size, k.size),
    ).tocsc()
    with catch_warnings():
        simplefilter("error", MatrixRankWarning)
        try:
            temperature = spsolve(matrix, rhs)
        except MatrixRankWarning as error:
            raise ValueError("2DVTN 热阻网络矩阵奇异") from error
    if not np.isfinite(temperature).all():
        raise ValueError("2DVTN 求解产生非有限温度")
    # Sum cold-face flux to avoid subtracting temperatures close to the hot-face value.
    return float(cold_g @ temperature[cold]) * (nx / ny)


def in_plane(mask: np.ndarray, width: float, height: float, km: float, kb: float) -> tuple[float, float]:
    scale = max(km, kb)
    k = np.where(mask, km / scale, kb / scale)
    if not (k > 0).all():
        raise ValueError("2DVTN 材料热导率比值超出浮点数范围")
    return scale * _direction(k, width, height), scale * _direction(k.T, height, width)
