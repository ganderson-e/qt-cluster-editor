"""Try the workspace: two made-up datasets, each clustered with HDBSCAN and OPTICS.

Needs scikit-learn (pip install scikit-learn). Run it twice: what you save in the window
is still there the second time.
"""

import numpy as np
from sklearn.cluster import HDBSCAN, OPTICS
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score, silhouette_score

from qt_cluster_editor import Workspace


def make_moons(rng):
    """Two interleaved crescents in three dimensions, with scattered noise."""
    angle = rng.uniform(0, np.pi, 500)
    upper = np.arange(500) < 250
    x = np.where(upper, np.cos(angle), 1 - np.cos(angle))
    y = np.where(upper, np.sin(angle), 0.5 - np.sin(angle))
    height = np.where(upper, x, -x)
    moons = np.column_stack([x, y, height]) + rng.normal(scale=0.06, size=(500, 3))
    noise = rng.uniform([-1.5, -1, -2.5], [2.5, 1.5, 1.5], size=(50, 3))
    return np.vstack([moons, noise])


def make_groups(rng):
    """Five groups of different density in four dimensions, with scattered noise."""
    centres = rng.uniform(-10, 10, size=(5, 4))
    spreads = [0.4, 0.6, 0.8, 1.2, 1.6]
    groups = [rng.normal(centre, spread, size=(120, 4))
              for centre, spread in zip(centres, spreads)]
    return np.vstack(groups + [rng.uniform(-12, 12, size=(60, 4))])


# Metrics take (X, labels) and return one number.

def noise_share(X, labels):
    return (labels == -1).mean()


def without_noise(score):
    def metric(X, labels):
        keep = labels != -1
        return score(X[keep], labels[keep])
    return metric


METRICS = {   # the first three are shown at the start; click "Metrics" for the others
    "Silhouette": without_noise(silhouette_score),
    "Davies-Bouldin": without_noise(davies_bouldin_score),
    "Noise share": noise_share,
    "Calinski-Harabasz": without_noise(calinski_harabasz_score),
    "Clusters": lambda X, labels: len(set(labels) - {-1}),
}


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    datasets = {"moons": (make_moons(rng), ["x", "y", "height"]),
                "groups": (make_groups(rng), ["a", "b", "c", "d"])}
    algorithms = {"hdbscan": (HDBSCAN, {"min_cluster_size": 15, "min_samples": 5}),
                  "optics": (OPTICS, {"min_samples": 10, "xi": 0.05})}

    ws = Workspace("demo-clusterings")
    for name, (X, columns) in datasets.items():
        for algorithm, (method, params) in algorithms.items():
            labels = method(**params).fit_predict(X)
            ws.add(name, X, labels, algorithm, params, columns=columns)

    editor = ws.edit(metrics=METRICS,
                     views={"moons": [["x", "y"], ["x", "height"]],
                            "groups": [["a", "b"], ["c", "d"]]})
    editor.show()   # waits until you close the window
    print(ws)   # what is in the folder now, with anything you saved
