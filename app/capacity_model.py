import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.preprocessing import OneHotEncoder

HOURS_PER_YEAR = 8760


def actual_capacity_factor(capacity_mw: float, generation_gwh: float) -> float:
    """How much of a plant's rated capacity it actually used over the
    year, worked backward from its real 2019 generation. 1.0 would mean
    it ran at full output every hour of the year.
    """
    return (generation_gwh * 1000) / (capacity_mw * HOURS_PER_YEAR)


class CapacityFactorModel:
    """Predicts a plant's capacity factor from its fuel type and size.

    Trained on the plants that DO have real 2019 generation data, so it
    can give the few plants without real data a per-plant guess instead
    of one fixed number per fuel type (the CAPACITY_FACTORS lookup table
    in emissions.py).
    """

    def __init__(self, regressor=None):
        self.encoder = OneHotEncoder(handle_unknown="ignore")
        # Defaults to LinearRegression — with ~310 rows spread across 12
        # fuel types, some fuel types only have a handful of examples, so
        # a model with more capacity to overfit (like a random forest)
        # needs to be compared carefully rather than assumed better.
        self.regressor = regressor if regressor is not None else LinearRegression()

    def fit(self, plants: list[tuple[float, str, float]]) -> None:
        """plants: (capacity_mw, primary_fuel, generation_gwh_2019)
        tuples, one per plant with real generation data."""
        fuels = [[fuel] for _, fuel, _ in plants]
        capacities = np.array([[capacity] for capacity, _, _ in plants])
        fuel_features = self.encoder.fit_transform(fuels).toarray()
        features = np.hstack([fuel_features, capacities])
        targets = [
            actual_capacity_factor(capacity, generation)
            for capacity, _, generation in plants
        ]
        self.regressor.fit(features, targets)

    def predict(self, primary_fuel: str, capacity_mw: float) -> float:
        fuel_features = self.encoder.transform([[primary_fuel]]).toarray()
        features = np.hstack([fuel_features, [[capacity_mw]]])
        predicted = self.regressor.predict(features)[0]
        # A capacity factor outside [0, 1] isn't physically meaningful,
        # but a linear model's prediction can land there anyway.
        return min(max(predicted, 0.0), 1.0)
