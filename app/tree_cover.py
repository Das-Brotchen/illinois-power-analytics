import ee

# A full year's worth of Dynamic World imagery at native 10m resolution is
# too much for Earth Engine to composite in one synchronous call ("User
# memory limit exceeded"). A single summer season (least cloud cover) at a
# coarser pixel scale keeps this fast enough to run once at app startup.
SAMPLE_START_DATE = "2024-06-01"
SAMPLE_END_DATE = "2024-09-01"
PIXEL_SCALE_METERS = 300
TREE_PROBABILITY_THRESHOLD = 0.5


def estimate_illinois_tree_cover_hectares() -> float:
    """How much of Illinois Dynamic World's model classifies as trees,
    based on a summer-2024 satellite composite. Requires ee.Initialize()
    to have already been called.
    """
    illinois = (
        ee.FeatureCollection("TIGER/2018/States")
        .filter(ee.Filter.eq("NAME", "Illinois"))
        .geometry()
    )

    tree_probability = (
        ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
        .filterDate(SAMPLE_START_DATE, SAMPLE_END_DATE)
        .filterBounds(illinois)
        .select("trees")
        .mean()
    )
    tree_mask = tree_probability.gt(TREE_PROBABILITY_THRESHOLD)
    tree_area_image = tree_mask.multiply(ee.Image.pixelArea())

    tree_area_m2 = (
        tree_area_image.reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=illinois,
            scale=PIXEL_SCALE_METERS,
            maxPixels=1e9,
            bestEffort=True,
        )
        .get("trees")
        .getInfo()
    )

    return tree_area_m2 / 10000
