from __future__ import annotations

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from .encoder import normalised

SAME_SPEAKER = 0.68
HALF_KNOWN_AFTER = 1.3


def trust(seconds: np.ndarray) -> np.ndarray:
    return np.sqrt(seconds / (seconds + HALF_KNOWN_AFTER))


def centroids(vectors: np.ndarray, labels: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    sums = np.zeros((int(labels.max()) + 1, vectors.shape[1]), dtype=np.float32)
    np.add.at(sums, labels, vectors * seconds[:, None])
    return normalised(sums)


def likeness(vectors: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    known = trust(seconds)
    return vectors @ vectors.T / np.outer(known, known)


def agglomerate(vectors: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    if len(vectors) < 2:
        return np.zeros(len(vectors), dtype=np.int64)
    distances = squareform(np.maximum(1.0 - likeness(vectors, seconds), 0.0), checks=False)
    tree = linkage(distances, method="average")
    return fcluster(tree, 1.0 - SAME_SPEAKER, criterion="distance").astype(np.int64) - 1


def join_similar(vectors: np.ndarray, labels: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    labels = labels.copy()
    while labels.max() > 0:
        alike = likeness(centroids(vectors, labels, seconds), np.bincount(labels, weights=seconds))
        np.fill_diagonal(alike, -1.0)
        first, second = sorted(divmod(int(alike.argmax()), len(alike)))
        if alike[first, second] < SAME_SPEAKER:
            break
        labels[labels == second] = first
        labels[labels > second] -= 1
    return labels


def smoothest_path(scores: np.ndarray, switching: np.ndarray) -> np.ndarray:
    steps, states = scores.shape
    origin = np.zeros((steps, states), dtype=np.int64)
    best = scores[0].copy()
    for step in range(1, steps):
        top = int(best.argmax())
        switched = best[top] - switching[step]
        stays = best >= switched
        origin[step] = np.where(stays, np.arange(states), top)
        best = np.where(stays, best, switched) + scores[step]
    path = np.empty(steps, dtype=np.int64)
    path[-1] = int(best.argmax())
    for step in range(steps - 1, 0, -1):
        path[step - 1] = origin[step, path[step]]
    return path
