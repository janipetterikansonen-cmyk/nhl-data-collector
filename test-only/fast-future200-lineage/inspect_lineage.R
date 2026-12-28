# Only inspect loaded function objects. Do not invoke the scraper.
stopifnot(Sys.getenv("GITHUB_REF")=="refs/heads/test-only/xg-replay59-20261225")
stopifnot(as.character(getRversion())=="4.6.2")
library(fastRhockey)
stopifnot(as.character(packageVersion("fastRhockey"))=="1.0.0")
ns <- asNamespace("fastRhockey")
out <- "lineage-evidence"
dir.create(out,showWarnings=FALSE)
dir.create(file.path(out,"functions"),showWarnings=FALSE)
names <- ls(ns,all.names=TRUE)
rows <- list()
for(n in names) {
  obj <- tryCatch(get(n,envir=ns,inherits=FALSE),error=function(e)NULL)
  if(!is.function(obj)) next
  lines <- deparse(obj,width.cutoff=500L,control=c("keepInteger","keepNA"))
  if(!length(lines)) next
  relevant <- grepl("nhl.*(pbp|play|event|shot)|helper.*(pbp|play|event|shot|xg)",n,ignore.case=TRUE) ||
    any(grepl("event_idx|eventId|sortOrder|event_id|nhl_game_pbp|play-by-play",lines))
  if(relevant) {
    filename <- paste0(sprintf("%04d",length(rows)+1L),".R")
    writeLines(lines,file.path(out,"functions",filename),useBytes=TRUE)
    rows[[length(rows)+1L]] <- list(name=n,file=filename,n_lines=length(lines),
      hits=which(grepl("event_idx|eventId|sortOrder|event_id|nhl_game_pbp|play-by-play",lines)))
  }
}
stopifnot(any(vapply(rows,function(x)identical(x$name,"nhl_game_pbp"),logical(1))))
pkg <- utils::packageDescription("fastRhockey")
jsonlite::write_json(list(scope="TEST_ONLY_FUNCTION_INSPECTION",production_approved=FALSE,
  package=as.character(pkg$Package),version=as.character(pkg$Version),license=as.character(pkg$License),
  r_version=as.character(getRversion()),package_archive_sha256="3ed5311ff35e1d2f762e03548514638b47c0539499043f16c5cf83e8f6afec66",
  functions=rows,nhl_calls=0L,real_locks=0L),file.path(out,"namespace-index.json"),auto_unbox=TRUE,pretty=TRUE)
writeLines(capture.output(sessionInfo()),file.path(out,"session.txt"))
cat("INSPECTED",length(rows),"FUNCTIONS; no scraper invocation\n")
