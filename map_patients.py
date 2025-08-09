# ---------------------------------------------------------------------------------------
# PURPOSE
# ---------------------------------------------------------------------------------------
# This script produces a choropleth map of patient counts aggregated to census tracts
# for Los Angeles County (FIPS 06037) and Orange County (FIPS 06059).
#
# NOTES ON SHAPE FILES:
# - TIGER/Line vs Cartographic:
#   • TIGER/Line: high-detail boundaries, suitable for analysis and precise mapping.
#   • Cartographic (cb_..._500k): generalized for small-scale maps (lighter & faster).
# - The script is currently pointed at the Cartographic Block Group shapefile (500k).
#   You can switch back to TIGER/Line by toggling the SHAPE_PATH lines.
#
# DATA REQUIREMENTS:
# - CSV must contain a "FIPS" field (12-digit block group code).
# - Shapefile directory must include .shp, .shx, .dbf, .prj (and usually .cpg).
#   Missing .shx often raises a pyogrio.errors.DataSourceError.
#
# LABELS:
# - County names are placed outside polygons on the left margin (no leader lines).
# - Island labels use manual coordinates; adjust as needed if you change the basemap,
#   CRS, or region extent. Alternative, label with external editor (Adobe Illustrator/Canva/Figma)
# ---------------------------------------------------------------------------------------

import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt

# Input paths for data files (CSV and Shapefile)
# You can switch between TIGER/Line and Cartographic by toggling the commented line.
# IMPORTANT: Ensure the shapefile folder contains all necessary sidecar files:
# .shp (geometry), .shx (shape index), .dbf (attributes), .prj (projection)
CSV_PATH = r'C:/Users/benne/Geocode/practice_data.csv'
# SHAPE_PATH = r'C:/Users/benne/Geocode/tl_2024_06_bg/tl_2024_06_bg.shp'  # TIGER/Line Block Groups (CA)
SHAPE_PATH = r"C:/Users/benne/Geocode/data/cb_2024_06_bg_500k.shp"  # Cartographic Block Groups (CA)

# ---------- 1) Load patient CSV ----------
# Read the CSV into a pandas DataFrame. Assumes a column "FIPS" exists.
# FIPS in spreadsheets often get auto-formatted as floats (e.g., '060590001001' -> 6.059e+11),
df_patients = pd.read_csv(CSV_PATH)
df_patients["FIPS"] = (
    df_patients["FIPS"].astype(str).str.split(".").str[0].str.zfill(12)
)

# Extract the first 11 digits for the TRACT code (SSCCCTTTTTT):
# - 2 digits: State (SS = '06' for California)
# - 3 digits: County (CCC = '037' LA, '059' OC)
# - 6 digits: Tract (TTTTTT)
df_patients["TRACT"] = df_patients["FIPS"].str[:11]

# Aggregate patient counts to the tract level for mapping.
# After this, 'tract_counts' contains unique 11-digit tract IDs and number of patients.
tract_counts = df_patients.groupby("TRACT").size().reset_index(name="patient_count")

# ---------- 2) Load CA Block Groups and filter to LA + Orange ----------
# Load Block Groups for ALL California from the selected shapefile.
gdf_bg = gpd.read_file(SHAPE_PATH)

# String prefixes for county selection using the composite GEOID if needed:
#   LA_PREFIX = "06037" (State 06, County 037)
#   OC_PREFIX = "06059" (State 06, County 059)
LA_PREFIX = "06037"
OC_PREFIX = "06059"

# Some shapefiles expose STATEFP/COUNTYFP fields; others may require slicing the GEOID.
# - Preferred: filter by STATEFP == "06" and COUNTYFP in {"037","059"}.
# - Fallback: use string-prefix match on GEOID to get the first 5 digits (SSCCC).
if {"STATEFP", "COUNTYFP"}.issubset(gdf_bg.columns):
    gdf_bg_target = gdf_bg[
        (gdf_bg["STATEFP"] == "06") &
        (gdf_bg["COUNTYFP"].isin(["037", "059"]))
    ]
else:
    gdf_bg_target = gdf_bg[
        gdf_bg["GEOID"].astype(str).str.startswith(LA_PREFIX) |
        gdf_bg["GEOID"].astype(str).str.startswith(OC_PREFIX)
    ]

# If this triggers, verify the shapefile fields (print columns) and ensure your paths are correct.
if gdf_bg_target.empty:
    raise RuntimeError("No LA/Orange County features found. Check shapefile columns.")


# ---------- 3) Dissolve to tracts ----------
# Block Group GEOID is 12 digits (SSCCCTTTTTTB), where:
#   - first 11 = TRACT (SSCCCTTTTTT)
#   - last 1  = BLOCK GROUP (B)
# derive the 11-digit TRACT and dissolve all Block Groups within each tract into a single polygon.
# Dissolving reduces visual clutter and aligns with the patient aggregation level.
gdf_bg_target["TRACT"] = gdf_bg_target["GEOID"].astype(str).str[:11]
gdf_tract_target = gdf_bg_target.dissolve(by="TRACT", as_index=False)


# ---------- 3b) Dissolve to counties ----------
# Build a 5-digit County FIPS (SSCCC) for each feature so can dissolve to county boundaries.
# This creates two county polygons: '06037' (Los Angeles) and '06059' (Orange).
if {"STATEFP", "COUNTYFP"}.issubset(gdf_bg_target.columns):
    county_code = (
        gdf_bg_target["STATEFP"].astype(str).str.zfill(2) +
        gdf_bg_target["COUNTYFP"].astype(str).str.zfill(3)
    )
else:
    county_code = gdf_bg_target["GEOID"].astype(str).str[:5]

gdf_bg_target = gdf_bg_target.assign(COUNTY=county_code)
gdf_counties = gdf_bg_target.dissolve(by="COUNTY", as_index=False)


# ---------- 4) Merge patient counts ----------
# Left-join tract-level patient counts onto the dissolved tract geometries.
# Any tract without patients gets a zero (for correct display in the colormap).
gdf_tract_target = gdf_tract_target.merge(tract_counts, on="TRACT", how="left")
gdf_tract_target["patient_count"] = gdf_tract_target["patient_count"].fillna(0).astype(int)


# ---------- 5) Plot ----------
# Create a Matplotlib figure/axes with a size appropriate for reports/presentations.
fig, ax = plt.subplots(1, 1, figsize=(12, 10))

# Tract choropleth (reddish scale):
# - column: 'patient_count' drives fill color
# - cmap='Reds' maps low counts to light pink, high counts to dark red
# - edgecolor='black' + small linewidth outlines each tract, aiding visual separation
# - legend shows the continuous scale with label "Number of Patients"
# - zorder=1 ensures this layer appears below the county borders and labels
gdf_tract_target.plot(
    column="patient_count",
    cmap="Reds",
    linewidth=0.3,
    ax=ax,
    edgecolor="black",
    legend=True,
    legend_kwds={"label": "Number of Patients", "orientation": "vertical"},
    zorder=1,
)

# County borders:
# Drawn twice to create a high-contrast double stroke:
# Improves readability
gdf_counties.plot(ax=ax, facecolor="none", edgecolor="white", linewidth=2.0, zorder=2)
gdf_counties.plot(ax=ax, facecolor="none", edgecolor="black", linewidth=0.85, zorder=3)


# ---------- 6) Add labels (far left, outside polygons) ----------
# Compute the bounding box of the tract layer to know the map extent.
xmin, ymin, xmax, ymax = gdf_tract_target.total_bounds

# xpad controls how much extra room open on the left for labels (as a fraction of map width).
# Increase xpad if labels still overlap or if longer text is used.
xpad = 0.18 * (xmax - xmin)  # adjust padding to move labels further left

# Apply adjusted limits: push left border outwards, keep right/top/bottom tight to data.
ax.set_xlim(xmin - xpad, xmax)
ax.set_ylim(ymin, ymax)

# Fixed X coordinate for all left-side labels (a bit to the right of the new left edge)
label_x = xmin - 0.02 * (xmax - xmin)

# County labels:
# Orange County is labeled at a manual coordinate to keep it outside the polygons reliably.
for _, row in gdf_counties.iterrows():
    cy = row.geometry.centroid.y
    if row["COUNTY"] == "06037":
        ax.text(label_x, cy, "Los Angeles County",
                ha='right', va='center', fontsize=12, fontweight='bold', color='black')

# Orange County label (manual coordinate):
ax.text(-117.40, 33.25, "Orange County", ha='right', fontsize=12, fontweight='bold', color='black')

# Island labels (manual coordinates for clarity):
# - If you change the shapefile, projection, or geographic extent, revisit these values.
ax.text(-118.70, 33.38, "Santa Catalina Island", ha='right', fontsize=10, fontweight='bold', color='black')
ax.text(-118.75, 32.92, "San Clemente Island", ha='right', fontsize=10, fontweight='bold', color='black')


# ---------- 7) Title and footnote ----------
ax.set_title("Patient Distribution by Census Tract — Los Angeles & Orange Counties", fontsize=16)

plt.figtext(0.5, 0.02, "* Two subjects from Ventura and Humboldt Counties have been excluded from this figure.",
            wrap=True, ha='center', fontsize=10, style='italic')

ax.axis("off")
plt.tight_layout(rect=[0, 0.04, 1, 0.96])
plt.show()
