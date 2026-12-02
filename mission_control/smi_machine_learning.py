"""Small, readable implementations of the algorithms named in the source video.

These classes favour auditability and deterministic behaviour over performance.
They intentionally expose a compact scikit-learn-like ``fit``/``predict`` API.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def _features(X: np.ndarray) -> np.ndarray:
    value = np.asarray(X, dtype=float)
    if value.ndim == 1:
        value = value.reshape(-1, 1)
    if value.ndim != 2 or value.shape[0] == 0:
        raise ValueError("X must be a non-empty 2D feature matrix")
    if not np.isfinite(value).all():
        raise ValueError("X contains NaN or infinite values")
    return value


def _target(y: np.ndarray, n: int, *, numeric: bool = False) -> np.ndarray:
    value = np.asarray(y, dtype=float if numeric else None).reshape(-1)
    if len(value) != n:
        raise ValueError("X and y must contain the same number of rows")
    if numeric and not np.isfinite(value).all():
        raise ValueError("y contains NaN or infinite values")
    return value


class StandardScaler:
    def fit(self, X: np.ndarray) -> StandardScaler:
        X = _features(X)
        self.mean_ = X.mean(axis=0)
        self.scale_ = X.std(axis=0)
        self.scale_[self.scale_ == 0] = 1.0
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        return (_features(X) - self.mean_) / self.scale_

    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        return self.fit(X).transform(X)


class LinearRegression:
    """Ordinary least squares using a stable pseudo-inverse."""

    def fit(self, X: np.ndarray, y: np.ndarray) -> LinearRegression:
        X = _features(X)
        y = _target(y, len(X), numeric=True)
        design = np.column_stack((np.ones(len(X)), X))
        coefficients = np.linalg.pinv(design) @ y
        self.intercept_ = float(coefficients[0])
        self.coef_ = coefficients[1:]
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return _features(X) @ self.coef_ + self.intercept_


class LogisticRegression:
    """Binary logistic regression trained by full-batch gradient descent."""

    def __init__(self, learning_rate: float = 0.1, epochs: int = 1500, l2: float = 0.0):
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.l2 = l2

    @staticmethod
    def _sigmoid(z: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-np.clip(z, -40, 40)))

    def fit(self, X: np.ndarray, y: np.ndarray) -> LogisticRegression:
        X = _features(X)
        y_raw = _target(y, len(X))
        self.classes_ = np.unique(y_raw)
        if len(self.classes_) != 2:
            raise ValueError("logistic regression requires exactly two classes")
        target = (y_raw == self.classes_[1]).astype(float)
        self.scaler_ = StandardScaler()
        scaled = self.scaler_.fit_transform(X)
        self.coef_ = np.zeros(scaled.shape[1])
        self.intercept_ = 0.0
        for _ in range(self.epochs):
            probabilities = self._sigmoid(scaled @ self.coef_ + self.intercept_)
            error = probabilities - target
            gradient = scaled.T @ error / len(scaled) + self.l2 * self.coef_
            self.coef_ -= self.learning_rate * gradient
            self.intercept_ -= self.learning_rate * float(error.mean())
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        scaled = self.scaler_.transform(X)
        positive = self._sigmoid(scaled @ self.coef_ + self.intercept_)
        return np.column_stack((1.0 - positive, positive))

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.classes_[(self.predict_proba(X)[:, 1] >= 0.5).astype(int)]


@dataclass
class _ClassificationNode:
    prediction: object
    feature: int | None = None
    threshold: float | None = None
    left: _ClassificationNode | None = None
    right: _ClassificationNode | None = None


class DecisionTreeClassifier:
    """CART-style classification tree using Gini impurity."""

    def __init__(self, max_depth: int = 5, min_samples_split: int = 2, max_features: int | None = None, random_state: int = 0):
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.max_features = max_features
        self.random_state = random_state

    @staticmethod
    def _majority(y: np.ndarray):
        values, counts = np.unique(y, return_counts=True)
        return values[np.argmax(counts)]

    @staticmethod
    def _gini(y: np.ndarray) -> float:
        if len(y) == 0:
            return 0.0
        _, counts = np.unique(y, return_counts=True)
        probabilities = counts / len(y)
        return float(1.0 - np.sum(probabilities**2))

    def fit(self, X: np.ndarray, y: np.ndarray) -> DecisionTreeClassifier:
        X = _features(X)
        y = _target(y, len(X))
        self.classes_ = np.unique(y)
        self._rng = np.random.default_rng(self.random_state)
        self.root_ = self._grow(X, y, 0)
        return self

    def _grow(self, X: np.ndarray, y: np.ndarray, depth: int) -> _ClassificationNode:
        node = _ClassificationNode(prediction=self._majority(y))
        if depth >= self.max_depth or len(y) < self.min_samples_split or len(np.unique(y)) == 1:
            return node
        feature_count = X.shape[1]
        take = feature_count if self.max_features is None else min(self.max_features, feature_count)
        feature_indices = self._rng.choice(feature_count, take, replace=False)
        best = None
        best_score = self._gini(y)
        for feature in feature_indices:
            values = np.unique(X[:, feature])
            if len(values) < 2:
                continue
            thresholds = (values[:-1] + values[1:]) / 2.0
            for threshold in thresholds:
                left = X[:, feature] <= threshold
                if left.all() or (~left).all():
                    continue
                score = (left.sum() * self._gini(y[left]) + (~left).sum() * self._gini(y[~left])) / len(y)
                if score < best_score - 1e-12:
                    best_score = score
                    best = (feature, float(threshold), left)
        if best is None:
            return node
        feature, threshold, left = best
        node.feature, node.threshold = feature, threshold
        node.left = self._grow(X[left], y[left], depth + 1)
        node.right = self._grow(X[~left], y[~left], depth + 1)
        return node

    def _predict_row(self, row: np.ndarray):
        node = self.root_
        while node.feature is not None:
            node = node.left if row[node.feature] <= node.threshold else node.right
        return node.prediction

    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.asarray([self._predict_row(row) for row in _features(X)])


class RandomForestClassifier:
    """Bootstrap aggregation of randomised decision trees."""

    def __init__(self, n_estimators: int = 25, max_depth: int = 6, max_features: int | None = None, random_state: int = 0):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.max_features = max_features
        self.random_state = random_state

    def fit(self, X: np.ndarray, y: np.ndarray) -> RandomForestClassifier:
        X = _features(X)
        y = _target(y, len(X))
        self.classes_ = np.unique(y)
        rng = np.random.default_rng(self.random_state)
        features = self.max_features or max(1, int(np.sqrt(X.shape[1])))
        self.trees_ = []
        for seed in rng.integers(0, 2**31 - 1, size=self.n_estimators):
            indices = rng.integers(0, len(X), size=len(X))
            tree = DecisionTreeClassifier(self.max_depth, max_features=features, random_state=int(seed))
            self.trees_.append(tree.fit(X[indices], y[indices]))
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        votes = np.asarray([tree.predict(X) for tree in self.trees_])
        output = []
        for column in votes.T:
            values, counts = np.unique(column, return_counts=True)
            output.append(values[np.argmax(counts)])
        return np.asarray(output)


@dataclass
class _RegressionNode:
    value: float
    feature: int | None = None
    threshold: float | None = None
    left: _RegressionNode | None = None
    right: _RegressionNode | None = None


class _RegressionTree:
    def __init__(self, max_depth: int = 2, min_samples_split: int = 2):
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split

    def fit(self, X: np.ndarray, y: np.ndarray) -> _RegressionTree:
        self.root_ = self._grow(_features(X), np.asarray(y, dtype=float), 0)
        return self

    def _grow(self, X: np.ndarray, y: np.ndarray, depth: int) -> _RegressionNode:
        node = _RegressionNode(float(y.mean()))
        if depth >= self.max_depth or len(y) < self.min_samples_split:
            return node
        best, best_loss = None, float(np.sum((y - y.mean()) ** 2))
        for feature in range(X.shape[1]):
            values = np.unique(X[:, feature])
            for threshold in (values[:-1] + values[1:]) / 2.0:
                left = X[:, feature] <= threshold
                if left.all() or (~left).all():
                    continue
                loss = np.sum((y[left] - y[left].mean()) ** 2) + np.sum((y[~left] - y[~left].mean()) ** 2)
                if loss < best_loss - 1e-12:
                    best_loss, best = float(loss), (feature, float(threshold), left)
        if best is None:
            return node
        feature, threshold, left = best
        node.feature, node.threshold = feature, threshold
        node.left = self._grow(X[left], y[left], depth + 1)
        node.right = self._grow(X[~left], y[~left], depth + 1)
        return node

    def _row(self, row: np.ndarray) -> float:
        node = self.root_
        while node.feature is not None:
            node = node.left if row[node.feature] <= node.threshold else node.right
        return node.value

    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.asarray([self._row(row) for row in _features(X)])


class GradientBoostingRegressor:
    """Squared-error gradient boosting with shallow regression trees."""

    def __init__(self, n_estimators: int = 40, learning_rate: float = 0.1, max_depth: int = 2):
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth

    def fit(self, X: np.ndarray, y: np.ndarray) -> GradientBoostingRegressor:
        X = _features(X)
        y = _target(y, len(X), numeric=True)
        self.initial_ = float(y.mean())
        prediction = np.full(len(y), self.initial_)
        self.trees_ = []
        for _ in range(self.n_estimators):
            tree = _RegressionTree(self.max_depth).fit(X, y - prediction)
            prediction += self.learning_rate * tree.predict(X)
            self.trees_.append(tree)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        X = _features(X)
        prediction = np.full(len(X), self.initial_)
        for tree in self.trees_:
            prediction += self.learning_rate * tree.predict(X)
        return prediction


class KNearestNeighborsClassifier:
    """Majority vote among the k closest Euclidean neighbours."""

    def __init__(self, n_neighbors: int = 5):
        if n_neighbors < 1:
            raise ValueError("n_neighbors must be positive")
        self.n_neighbors = n_neighbors

    def fit(self, X: np.ndarray, y: np.ndarray) -> KNearestNeighborsClassifier:
        X = _features(X)
        self.y_ = _target(y, len(X))
        self.scaler_ = StandardScaler()
        self.X_ = self.scaler_.fit_transform(X)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        queries = self.scaler_.transform(X)
        result = []
        for row in queries:
            distances = np.sum((self.X_ - row) ** 2, axis=1)
            neighbours = self.y_[np.argsort(distances)[: min(self.n_neighbors, len(self.X_))]]
            values, counts = np.unique(neighbours, return_counts=True)
            result.append(values[np.argmax(counts)])
        return np.asarray(result)


class KMeans:
    """Unsupervised k-means clustering with k-means++ initialisation."""

    def __init__(self, n_clusters: int = 3, max_iter: int = 200, tolerance: float = 1e-5, random_state: int = 0):
        if not isinstance(n_clusters, (int, np.integer)) or n_clusters < 1:
            raise ValueError("n_clusters must be a positive integer")
        if not isinstance(max_iter, (int, np.integer)) or max_iter < 1:
            raise ValueError("max_iter must be a positive integer")
        if not np.isfinite(tolerance) or tolerance < 0:
            raise ValueError("tolerance must be finite and nonnegative")
        self.n_clusters = n_clusters
        self.max_iter = max_iter
        self.tolerance = tolerance
        self.random_state = random_state

    def fit(self, X: np.ndarray) -> KMeans:
        X = _features(X)
        if self.n_clusters < 1 or self.n_clusters > len(X):
            raise ValueError("n_clusters must be between 1 and the number of rows")
        rng = np.random.default_rng(self.random_state)
        centres = [X[rng.integers(len(X))]]
        distance = np.full(len(X), np.inf)
        while len(centres) < self.n_clusters:
            distance = np.minimum(distance, np.sum((X - centres[-1]) ** 2, axis=1))
            total = float(distance.sum())
            probabilities = distance / total if total else np.full(len(X), 1 / len(X))
            centres.append(X[rng.choice(len(X), p=probabilities)])
        centres = np.asarray(centres, dtype=float)
        for iteration in range(1, self.max_iter + 1):
            labels = self._nearest(X, centres)
            updated = np.asarray([X[labels == index].mean(axis=0) if np.any(labels == index) else centres[index] for index in range(self.n_clusters)])
            if np.max(np.abs(updated - centres)) <= self.tolerance:
                centres = updated
                break
            centres = updated
        self.cluster_centers_ = centres
        self.labels_ = self.predict(X)
        self.n_iter_ = iteration
        self.inertia_ = float(np.sum((X - centres[self.labels_]) ** 2))
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        X = _features(X)
        return self._nearest(X, self.cluster_centers_)

    @staticmethod
    def _nearest(X: np.ndarray, centres: np.ndarray) -> np.ndarray:
        labels = np.zeros(len(X), dtype=np.intp)
        for start in range(0, len(X), 256):
            block = X[start:start + 256]
            best = np.full(len(block), np.inf)
            for index, centre in enumerate(centres):
                distance = np.sum((block - centre) ** 2, axis=1)
                better = distance < best
                labels[start:start + len(block)][better] = index
                best[better] = distance[better]
        return labels

    def fit_predict(self, X: np.ndarray) -> np.ndarray:
        return self.fit(X).labels_



class MiniBatchKMeans(KMeans):
    """Deterministic online centroid updates with bounded batches."""

    def fit(self, X: np.ndarray) -> MiniBatchKMeans:
        X = _features(X)
        if self.n_clusters > len(X):
            raise ValueError("n_clusters exceeds rows")
        rng = np.random.default_rng(self.random_state)
        centres = X[rng.choice(len(X), self.n_clusters, replace=False)].copy()
        counts = np.zeros(self.n_clusters, dtype=np.int64)
        for iteration in range(1, self.max_iter + 1):
            previous = centres.copy()
            for start in range(0, len(X), 256):
                if start == 0:
                    order = rng.permutation(len(X))
                batch = X[order[start:start + 256]]
                labels = self._nearest(batch, centres)
                for index in np.unique(labels):
                    members = batch[labels == index]
                    count = len(members)
                    total = counts[index] + count
                    centres[index] += (members.mean(axis=0) - centres[index]) * (count / total)
                    counts[index] = total
            if np.max(np.abs(centres - previous)) <= self.tolerance:
                break
        self.cluster_centers_ = centres
        self.labels_ = self.predict(X)
        self.n_iter_ = iteration
        self.inertia_ = float(np.sum((X - centres[self.labels_]) ** 2))
        return self


class DBSCAN:
    """Density clustering with on-demand neighbourhoods, no pairwise matrix."""

    def __init__(self, eps: float = 0.5, min_samples: int = 5):
        if not np.isfinite(eps) or eps <= 0:
            raise ValueError("eps must be finite and positive")
        if not isinstance(min_samples, (int, np.integer)) or min_samples < 1:
            raise ValueError("min_samples must be a positive integer")
        self.eps = eps
        self.min_samples = min_samples

    def fit(self, X: np.ndarray) -> DBSCAN:
        X = _features(X)
        if len(X) > 2000 or X.shape[1] > 64:
            raise ValueError("density workload exceeds resource limit")
        labels = np.full(len(X), -1, dtype=np.intp)
        visited = np.zeros(len(X), dtype=bool)

        def neighbours(index):
            return np.flatnonzero(np.linalg.norm(X - X[index], axis=1) <= self.eps)

        cluster = 0
        for index in range(len(X)):
            if visited[index]:
                continue
            visited[index] = True
            near = neighbours(index)
            if len(near) < self.min_samples:
                continue
            labels[index] = cluster
            queued = np.zeros(len(X), dtype=bool)
            queued[near] = True
            queue = near.tolist()
            cursor = 0
            while cursor < len(queue):
                point = queue[cursor]
                cursor += 1
                if not visited[point]:
                    visited[point] = True
                    near = neighbours(point)
                    if len(near) >= self.min_samples:
                        fresh = near[~queued[near]]
                        queued[fresh] = True
                        queue.extend(fresh.tolist())
                if labels[point] == -1:
                    labels[point] = cluster
            cluster += 1
        self.labels_ = labels
        return self

    def fit_predict(self, X: np.ndarray) -> np.ndarray:
        return self.fit(X).labels_



class HDBSCAN:
    """Euclidean mutual-reachability hierarchy with excess-of-mass selection."""

    def __init__(self, min_cluster_size=5, min_samples=5):
        if not isinstance(min_cluster_size, (int, np.integer)) or min_cluster_size < 2:
            raise ValueError("invalid min_cluster_size")
        if not isinstance(min_samples, (int, np.integer)) or min_samples < 1:
            raise ValueError("invalid min_samples")
        self.min_cluster_size = min_cluster_size
        self.min_samples = min_samples

    def fit(self, X):
        X = _features(X)
        n = len(X)
        if n > 2000 or X.shape[1] > 64:
            raise ValueError("density workload exceeds resource limit")
        self.labels_ = np.full(n, -1, dtype=np.intp)
        if n < self.min_cluster_size or n <= self.min_samples:
            return self
        def distances(i):
            d = np.linalg.norm(X - X[i], axis=1)
            if not np.isfinite(d).all():
                raise ValueError("distance overflow")
            return d
        core = np.array([np.partition(distances(i), self.min_samples)[self.min_samples] for i in range(n)])
        # Prim MST: retain only one candidate edge per point.
        used = np.zeros(n, dtype=bool)
        best = np.full(n, np.inf)
        parent = np.full(n, -1, dtype=int)
        best[0] = 0
        edges = []
        for _ in range(n):
            i = int(np.argmin(np.where(used, np.inf, best)))
            if parent[i] >= 0:
                edges.append((float(best[i]), int(parent[i]), i))
            used[i] = True
            d = np.maximum(np.maximum(distances(i), core), core[i])
            better = (~used) & (d < best)
            best[better] = d[better]
            parent[better] = i
        # Single-linkage tree built from MST edges.
        roots = list(range(n))
        nodes = list(range(n))
        children = {}
        sizes = {i: 1 for i in range(n)}
        def root(i):
            while roots[i] != i:
                roots[i] = roots[roots[i]]
                i = roots[i]
            return i
        for weight, a, b in sorted(edges):
            a, b = root(a), root(b)
            left, right = nodes[a], nodes[b]
            node = n + len(children)
            children[node] = (left, right, weight)
            sizes[node] = sizes[left] + sizes[right]
            roots[b] = a
            nodes[a] = node
        top = nodes[root(0)]
        # Finite lambda ceiling for coincident observations.
        positive = [w for w, _, _ in edges if w > 0]
        ceiling = min(1e300, 2 / max(min(positive, default=1.0), 1e-300))
        def leaves(node):
            stack = [node]
            while stack:
                v = stack.pop()
                if v < n:
                    yield v
                else:
                    stack.extend(children[v][:2])
        # Condense small branches, accumulating point lifetimes.
        records = [{"birth": 0., "stability": 0., "node": top, "children": []}]
        stack = [(top, 0)]
        while stack:
            node, cid = stack.pop()
            rec = records[cid]
            if node < n:
                rec["stability"] += ceiling - rec["birth"]
                continue
            a, b, weight = children[node]
            lam = min(ceiling, 1 / max(weight, 1e-300))
            large = [v for v in (a,b) if sizes[v] >= self.min_cluster_size]
            if len(large) == 2:
                rec["stability"] += sizes[node] * (lam - rec["birth"])
                for v in large:
                    idx = len(records)
                    records.append({"birth": lam, "stability": 0., "node": v, "children": []})
                    rec["children"].append(idx)
                    stack.append((v, idx))
            elif len(large) == 1:
                v = large[0]
                rec["stability"] += (sizes[node] - sizes[v]) * (lam - rec["birth"])
                stack.append((v, cid))
            else:
                rec["stability"] += sizes[node] * (lam - rec["birth"])
        scores = {}
        chosen = {}
        for cid in reversed(range(len(records))):
            rec = records[cid]
            subs = rec["children"]
            score = sum(scores[k] for k in subs)
            if cid != 0 and rec["stability"] >= score:
                scores[cid] = rec["stability"]
                chosen[cid] = [cid]
            else:
                scores[cid] = score
                chosen[cid] = [v for k in subs for v in chosen[k]]
        for label, cid in enumerate(chosen[0]):
            self.labels_[list(leaves(records[cid]["node"]))] = label
        return self

    def fit_predict(self, X):
        return self.fit(X).labels_


class NeuralNetworkClassifier:
    """A configurable multilayer binary neural network trained by backpropagation."""

    def __init__(self, hidden_units: int | tuple[int, ...] = (8, 8), learning_rate: float = 0.1, epochs: int = 2500, random_state: int = 0):
        self.hidden_layers = (hidden_units,) if isinstance(hidden_units, int) else tuple(hidden_units)
        if not self.hidden_layers or any(width < 1 for width in self.hidden_layers):
            raise ValueError("at least one positive hidden-layer width is required")
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.random_state = random_state

    @staticmethod
    def _sigmoid(value: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-np.clip(value, -40, 40)))

    def fit(self, X: np.ndarray, y: np.ndarray) -> NeuralNetworkClassifier:
        X = _features(X)
        raw = _target(y, len(X))
        self.classes_ = np.unique(raw)
        if len(self.classes_) != 2:
            raise ValueError("neural network currently requires exactly two classes")
        target = (raw == self.classes_[1]).astype(float).reshape(-1, 1)
        self.scaler_ = StandardScaler()
        scaled = self.scaler_.fit_transform(X)
        rng = np.random.default_rng(self.random_state)
        widths = (scaled.shape[1],) + self.hidden_layers + (1,)
        self.weights_ = [rng.normal(0, np.sqrt(2 / widths[index]), (widths[index], widths[index + 1])) for index in range(len(widths) - 1)]
        self.biases_ = [np.zeros((1, width)) for width in widths[1:]]
        for _ in range(self.epochs):
            activations = [scaled]
            for weights, bias in zip(self.weights_[:-1], self.biases_[:-1]):
                activations.append(np.tanh(activations[-1] @ weights + bias))
            output = self._sigmoid(activations[-1] @ self.weights_[-1] + self.biases_[-1])
            delta = (output - target) / len(scaled)
            weight_gradients = [np.empty(0)] * len(self.weights_)
            bias_gradients = [np.empty(0)] * len(self.biases_)
            weight_gradients[-1] = activations[-1].T @ delta
            bias_gradients[-1] = delta.sum(axis=0, keepdims=True)
            for layer in range(len(self.weights_) - 2, -1, -1):
                delta = (delta @ self.weights_[layer + 1].T) * (1 - activations[layer + 1] ** 2)
                weight_gradients[layer] = activations[layer].T @ delta
                bias_gradients[layer] = delta.sum(axis=0, keepdims=True)
            for layer in range(len(self.weights_)):
                self.weights_[layer] -= self.learning_rate * weight_gradients[layer]
                self.biases_[layer] -= self.learning_rate * bias_gradients[layer]
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        scaled = self.scaler_.transform(X)
        activation = scaled
        for weights, bias in zip(self.weights_[:-1], self.biases_[:-1]):
            activation = np.tanh(activation @ weights + bias)
        positive = self._sigmoid(activation @ self.weights_[-1] + self.biases_[-1]).reshape(-1)
        return np.column_stack((1 - positive, positive))

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.classes_[(self.predict_proba(X)[:, 1] >= 0.5).astype(int)]
