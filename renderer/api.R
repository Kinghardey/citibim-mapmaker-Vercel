library(httr2)
source("R/citibim_map.R")
SB <- Sys.getenv("SUPABASE_URL"); KEY <- Sys.getenv("SUPABASE_ANON_KEY")

# Calls Storage as the signed-in user, so the bucket policy applies
storage <- function(path, token)
  request(paste0(SB, "/storage/v1/object/maps/", path)) |>
    req_headers(apikey = KEY, Authorization = token)

#* @filter cors
function(req, res) {
  res$setHeader("Access-Control-Allow-Origin", Sys.getenv("WEB_ORIGIN"))
  res$setHeader("Access-Control-Allow-Headers", "authorization, content-type")
  if (req$REQUEST_METHOD == "OPTIONS") { res$status <- 204; return(list()) }
  plumber::forward()
}

#* @post /render
#* @serializer unboxedJSON
function(req, res, path, title = "Map title", writeup = "", nodata = "") {
  token <- req$HTTP_AUTHORIZATION
  ok <- !is.null(token) && grepl("^[A-Za-z0-9-]+/[A-Za-z0-9._-]+\\.(tif|tiff|gpkg|geojson)$", path)
  if (!ok) { res$status <- 400; return(list(error = "Sign in and choose a GeoTIFF, GeoPackage or GeoJSON file.")) }
  tryCatch({
    src <- tempfile(fileext = paste0(".", tools::file_ext(path)))
    out <- tempfile(fileext = ".png")
    on.exit(unlink(c(src, out)))
    storage(path, token) |> req_perform(path = src)
    layer <- src
    if (nzchar(nodata) && grepl("tiff?$", path)) {
      layer <- terra::rast(src); terra::NAflag(layer) <- as.numeric(nodata)
    }
    citibim_map(raster = layer, title = title, writeup = writeup, logo = "logo.png",
                inset = NULL, out_file = out, dpi = 90, max_cells = 5e5)
    result <- paste0(path, ".preview.png")
    storage(result, token) |> req_method("POST") |>
      req_headers(`x-upsert` = "true") |> req_body_file(out, type = "image/png") |> req_perform()
    list(result = result)
  }, error = function(e) { res$status <- 500; list(error = conditionMessage(e)) })
}
