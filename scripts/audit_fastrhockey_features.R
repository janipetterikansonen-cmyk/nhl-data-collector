library(fastRhockey)
library(jsonlite)
ns <- asNamespace("fastRhockey")
for(n in c("helper_nhl_prepare_xg_data","helper_nhl_calculate_xg")) {cat(n,"\n");print(body(get(n,envir=ns)))}
d <- nhl_game_pbp(2026020439)
p <- get("helper_nhl_prepare_xg_data",envir=ns)(d)
cat("PREPARED_COLUMNS\n");print(names(p));print(dim(p))
write_json(list(columns=names(p),dimensions=dim(p),prepare=capture.output(print(body(get("helper_nhl_prepare_xg_data",envir=ns)))),calculate=capture.output(print(body(get("helper_nhl_calculate_xg",envir=ns))))),"fastrhockey-features.json",auto_unbox=TRUE)
