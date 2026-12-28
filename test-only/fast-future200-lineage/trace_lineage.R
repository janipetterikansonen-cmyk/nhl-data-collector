# Read-only offline exact package replay with instrumentation before column removal.
stopifnot(Sys.getenv("GITHUB_REF")=="refs/heads/test-only/xg-replay59-20261225")
library(fastRhockey)
stopifnot(as.character(packageVersion("fastRhockey"))=="1.0.0",as.character(getRversion())=="4.6.2")
ns <- asNamespace("fastRhockey")
out <- "lineage-evidence"
dir.create(out,showWarnings=FALSE); dir.create(file.path(out,"all-functions"),showWarnings=FALSE)
# Export actual namespace function bodies, no keyword filter that could omit a wrapper.
index <- list()
for(n in ls(ns,all.names=TRUE)) {
  v <- tryCatch(get(n,envir=ns,inherits=FALSE),error=function(e)NULL)
  if(!is.function(v))next
  f<-paste0(sprintf("%04d",length(index)+1L),".R")
  writeLines(deparse(v,width.cutoff=500L,control=c("keepInteger","keepNA")),file.path(out,"all-functions",f),useBytes=TRUE)
  index[[length(index)+1L]]<-list(name=n,file=f)
}
jsonlite::write_json(index,file.path(out,"all-functions-index.json"),auto_unbox=TRUE,pretty=TRUE)
# Instrument the specific installed function, not a rewritten implementation.
stopifnot(all(c(".build_pbp",".parse_game_rosters",".finalize_columns",".retry_request") %in% ls(ns,all.names=TRUE)))
capture <- function(pbp) {
  stopifnot(is.data.frame(pbp))
  cols <- intersect(c("eventId","sortOrder","event_idx","event_id","event_type","period","period_type","period_time","event_team_abbr","event_player_1_id","event_goalie_id","secondary_type","x","y","xg","game_id"),names(pbp))
  .GlobalEnv$.lineage_capture[[length(.GlobalEnv$.lineage_capture)+1L]] <- list(columns=names(pbp),rows=pbp[,cols,drop=FALSE])
  invisible(NULL)
}
assign(".lineage_capture_fn",capture,.GlobalEnv)
trace(".finalize_columns",tracer=quote(.GlobalEnv$.lineage_capture_fn(pbp)),where=ns,print=FALSE)
# Ensure any attempt to fetch NHL through package code fails. Runner also disables network.
trace(".retry_request",tracer=quote(stop("OFFLINE_LINEAGE_NETWORK_BLOCKED",call.=FALSE)),where=ns,print=FALSE)
verdicts <- list()
for(g in c(2026020319L,2026020487L)){
  .GlobalEnv$.lineage_capture <- list()
  dir <- file.path("frozen-input","source-snapshot-evidence",as.character(g))
  raw <- jsonlite::fromJSON(file.path(dir,"official-before.json"),simplifyVector=TRUE,flatten=TRUE)
  stopifnot(raw$id==g,raw$gameState=="OFF")
  status <- tryCatch({
    roster <- get(".parse_game_rosters",ns)(raw)
    # No shifts: the original shift source response was not in the old snapshot.
    result <- get(".build_pbp",ns)(raw,roster,g,FALSE)
    stopifnot(is.data.frame(result),length(.GlobalEnv$.lineage_capture)>0L)
    cols <- intersect(c("event_idx","event_id","event_type","period","period_type","period_time","event_team_abbr","event_player_1_id","event_goalie_id","secondary_type","x","y","xg","game_id"),names(result))
    jsonlite::write_json(result[,cols,drop=FALSE],file.path(out,paste0(g,"-no-shifts-output.json")),auto_unbox=TRUE,na="null",null="null",digits=NA)
    jsonlite::write_json(.GlobalEnv$.lineage_capture,file.path(out,paste0(g,"-before-finalize.json")),auto_unbox=TRUE,na="null",null="null",digits=NA)
    list(id=g,status="OFFLINE_REPLAY_COMPLETE",rows=nrow(result),captures=length(.GlobalEnv$.lineage_capture),direct_final_id=any(vapply(.GlobalEnv$.lineage_capture,function(x)"eventId" %in% x$columns,logical(1))))
  },error=function(e)list(id=g,status="HOLD",error=conditionMessage(e)))
  verdicts[[length(verdicts)+1L]] <- status
  print(status)
}
untrace(".finalize_columns",where=ns)
untrace(".retry_request",where=ns)
jsonlite::write_json(list(scope="TEST_ONLY_OFFLINE_TRACE",production_approved=FALSE,nhl_calls=0L,real_locks=0L,include_shifts=FALSE,results=verdicts),file.path(out,"trace-summary.json"),auto_unbox=TRUE,pretty=TRUE)
# A failed or partial trace is not PASS, but evidence still uploads.
stopifnot(all(vapply(verdicts,function(x)x$status=="OFFLINE_REPLAY_COMPLETE",logical(1))))
