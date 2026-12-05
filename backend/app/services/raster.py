import rasterio


def get_raster_metadata(file_path: str) -> dict:
    with rasterio.open(file_path) as src:
        return {
            "filename": src.name.split("/")[-1],
            "width": src.width,
            "height": src.height,
            "band_count": src.count,
            "crs": str(src.crs) if src.crs else None,
            "bounds": {
                "left": src.bounds.left,
                "bottom": src.bounds.bottom,
                "right": src.bounds.right,
                "top": src.bounds.top,
            },
            "resolution": {
                "x": src.res[0],
                "y": src.res[1],
            },
            "driver": src.driver,
            "dtype": src.dtypes[0],
            "nodata": src.nodata,
        }
        
        #this function retrieves metadata from a raster file using the rasterio library. It opens the raster file specified by the file_path, extracts various properties such as dimensions, coordinate reference system (CRS), bounds, resolution, driver, data type, and nodata value, and returns this information in a dictionary format.