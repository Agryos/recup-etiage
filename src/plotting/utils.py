from src.model.enums import GeographicScaleClip,MeteoFranceDataType
from src.config.paths import OUTPUT_DIR,DATA_DIR
from pathlib import Path
import pandas as pd
import geopandas as gpd
import src.io.download_meteoFrance as DMeteo
from functools import cache

@cache
def get_all_geographic_geodf(geographic_scale:GeographicScaleClip):
    match geographic_scale:
        case GeographicScaleClip.REGION_BASSIN | GeographicScaleClip.REGION_ADMINISTRATIVE:
            chemin_archive = OUTPUT_DIR / "meteoFrance" / "downloaded_data" / "delimitation_qgis_archive" / "regions-100m.geojson.gz"
            chemin = OUTPUT_DIR / "meteoFrance" / "downloaded_data" / "delimitation_qgis" / "regions-100m.geojson"
            id_data_gouv = "225bbf1f-13c4-4913-bd8a-55c2f28e0149"
        case GeographicScaleClip.DEPARTEMENT_BASSIN | GeographicScaleClip.DEPARTEMENT_ADMINISTRATIF:
            chemin_archive = OUTPUT_DIR / "meteoFrance" / "downloaded_data" / "delimitation_qgis_archive" / "departements-50m.geojson.gz"
            chemin = OUTPUT_DIR / "meteoFrance" / "downloaded_data" / "delimitation_qgis" / "departements-50m.geojson"
            id_data_gouv = "14587662-7136-44c7-954c-3080baa1886e"
        case GeographicScaleClip.BASSIN:
            chemin_archive = OUTPUT_DIR / "meteoFrance" / "downloaded_data" / "delimitation_qgis_archive" / "BassinHydrographique_FXX-geojson.zip"
            chemin = OUTPUT_DIR / "meteoFrance" / "downloaded_data" / "delimitation_qgis" / "BassinHydrographique_FXX.geojson"
            id_data_gouv = "6e7e3ed9-3e63-4c23-9ed7-65554b6641d2"
        case GeographicScaleClip.ECOREGION_HYDROLOGIQUE:
            chemin_archive = OUTPUT_DIR / "meteoFrance" / "downloaded_data" / "delimitation_qgis_archive" / "Climato_hydro_region.geojson.zip"
            chemin = OUTPUT_DIR / "meteoFrance" / "downloaded_data" / "delimitation_qgis" / "Climato_hydro_region.geojson"
            id_data_gouv = ""
        case _:
            raise NotImplementedError

    if not chemin.exists():
        DMeteo.download_and_extract(id_data_gouv, chemin_archive, chemin)
        # Le zip peut extraire dans un sous-dossier : on cherche le fichier
        if not chemin.exists():
            candidats = list(chemin.parent.rglob(chemin.name))
            if candidats:
                candidats[0].rename(chemin)
            else:
                raise FileNotFoundError(f"Fichier non trouvé après extraction : {chemin}")
    df_tout_departement = gpd.read_file(chemin).to_crs(crs="EPSG:27572")
    return df_tout_departement


def get_geographic_element(geographic_scale:GeographicScaleClip, code:str):
    df = get_all_geographic_geodf(geographic_scale)
    match geographic_scale:
        case GeographicScaleClip.BASSIN:
            nom_colonne = "CdBH"
        case GeographicScaleClip.DEPARTEMENT_BASSIN | GeographicScaleClip.DEPARTEMENT_ADMINISTRATIF:
            nom_colonne = "code"
        case GeographicScaleClip.REGION_BASSIN | GeographicScaleClip.REGION_ADMINISTRATIVE:
            nom_colonne = "code"
        case GeographicScaleClip.ECOREGION_HYDROLOGIQUE:
            nom_colonne = "code"
        case _:
            raise NotImplementedError

    df_departement = df[df[nom_colonne] == code]
    return df_departement

def get_bassin_versant(code:str) -> gpd.GeoDataFrame:
    df = get_all_geographic_geodf(GeographicScaleClip.BASSIN)
    df_bassin = df[df["CdBH"] == code]
    return df_bassin
