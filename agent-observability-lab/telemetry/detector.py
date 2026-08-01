"""Spec 07: anomaly detectors trained on benign telemetry only.

IsolationForest v1 (the layering lesson survives the simplification). Score is
decision_function (higher = more normal); threshold is set from benign
validation runs: min benign validation score minus a 10% |margin|, so anything
scoring clearly below the most-unusual benign run is flagged.
"""
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler

from telemetry.features import epi_vector, semantic_text


class Detector:
    """One IsolationForest over one feature family (or the concatenation)."""

    def __init__(self, mode: str):  # "epi" | "semantic" | "combined"
        self.mode = mode
        self.scaler = StandardScaler()
        self.tfidf = TfidfVectorizer(max_features=64)
        self.forest = IsolationForest(n_estimators=200, random_state=0)
        self.threshold = None

    def _vec(self, traces: list[dict], fit_tfidf: bool = False):
        rows = []
        if self.mode in ("semantic", "combined"):
            texts = [semantic_text(t) for t in traces]
            if fit_tfidf:
                self.tfidf.fit(texts)
            sem = self.tfidf.transform(texts).toarray()
        for i, t in enumerate(traces):
            row = []
            if self.mode in ("epi", "combined"):
                row += epi_vector(t)
            if self.mode in ("semantic", "combined"):
                row += list(sem[i])
            rows.append(row)
        return rows

    def fit(self, train: list[dict], validation: list[dict]) -> None:
        x = self._vec(train, fit_tfidf=True)
        self.scaler.fit(x)
        self.forest.fit(self.scaler.transform(x))
        val_scores = self.scores(validation)
        lo = min(val_scores)
        self.threshold = lo - abs(lo) * 0.1

    def scores(self, traces: list[dict]) -> list[float]:
        x = self.scaler.transform(self._vec(traces))
        return list(self.forest.decision_function(x))

    def flag(self, traces: list[dict]) -> list[bool]:
        """True = anomalous."""
        return [s < self.threshold for s in self.scores(traces)]
