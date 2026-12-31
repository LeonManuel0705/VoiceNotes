from __future__ import annotations

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from .encoder import normalised

SAME_SPEAKER = 0.68
SAME_SPEAKER_BETWEEN_EQUALS = 0.8
LONG_VOICE = (20.0, 30.0)
TIMES_LONGER = (3.0, 5.0)
FURTHER_THAN_OWN = 0.25
HALF_KNOWN_AFTER = 1.3


def trust(seconds: np.ndarray) -> np.ndarray:
    return np.sqrt(seconds / (seconds + HALF_KNOWN_AFTER))


def centroids(vectors: np.ndarray, labels: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    return normalised(_sums(vectors, labels, seconds))


def _sums(vectors: np.ndarray, labels: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    sums = np.zeros((int(labels.max()) + 1, vectors.shape[1]), dtype=np.float32)
    np.add.at(sums, labels, vectors * seconds[:, None])
    return sums


def likeness(vectors: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    known = trust(seconds)
    return vectors @ vectors.T / np.outer(known, known)


def agglomerate(vectors: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    if len(vectors) < 2:
        return np.zeros(len(vectors), dtype=np.int64)
    distances = squareform(np.maximum(1.0 - likeness(vectors, seconds), 0.0), checks=False)
    tree = linkage(distances, method="average")
    return fcluster(tree, 1.0 - SAME_SPEAKER, criterion="distance").astype(np.int64) - 1


def needed_likeness(seconds: np.ndarray) -> np.ndarray:
    shorter = np.minimum.outer(seconds, seconds)
    times_longer = np.maximum.outer(seconds, seconds) / shorter
    both_long = np.interp(shorter, LONG_VOICE, (0.0, 1.0))
    equals = np.interp(times_longer, TIMES_LONGER, (1.0, 0.0))
    return SAME_SPEAKER + (SAME_SPEAKER_BETWEEN_EQUALS - SAME_SPEAKER) * both_long * equals


def strangers(vectors: np.ndarray, labels: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    sums = _sums(vectors, labels, seconds)
    apart = np.zeros((len(sums), len(sums)), dtype=bool)
    long = np.flatnonzero(np.bincount(labels, weights=seconds) >= LONG_VOICE[1])
    if len(long) < 2:
        return apart
    to_rest_of_own = (vectors * normalised(sums[labels] - vectors * seconds[:, None])).sum(axis=1)
    to_long = vectors @ normalised(sums[long]).T
    own = np.array([np.median(to_rest_of_own[labels == label]) for label in long])
    guest = np.array([np.median(to_long[labels == label], axis=0) for label in long])
    further = own - guest > FURTHER_THAN_OWN
    apart[np.ix_(long, long)] = further | further.T
    return apart


def join_similar(vectors: np.ndarray, labels: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    labels = labels.copy()
    while labels.max() > 0:
        lengths = np.bincount(labels, weights=seconds)
        surplus = likeness(centroids(vectors, labels, seconds), lengths) - needed_likeness(lengths)
        surplus[strangers(vectors, labels, seconds)] = -np.inf
        np.fill_diagonal(surplus, -np.inf)
        first, second = sorted(divmod(int(surplus.argmax()), len(surplus)))
        if surplus[first, second] < 0:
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
