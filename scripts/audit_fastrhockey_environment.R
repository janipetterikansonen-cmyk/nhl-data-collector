library(jsonlite)
m <- fromJSON("data/audit/fastrhockey-environment-observed-20261222.json")
stopifnot(as.character(getRversion()) == m$R)
actual <- vapply(names(m$packages), function(p) as.character(packageVersion(p)), character(1))
expected <- vapply(m$packages, function(v) as.character(package_version(v)), character(1))
stopifnot(identical(names(actual), names(expected)))
delta <- names(actual)[actual != expected]
if(length(delta)) {
 print(data.frame(package=delta, expected=expected[delta], actual=actual[delta]))
 stop("Package version mismatch")
}
stopifnot(identical(actual, expected))
library(fastRhockey)
library(xgboost)
files <- list.files(system.file(package="fastRhockey"), recursive=TRUE, full.names=TRUE)
hashes <- vapply(files, function(f) digest::digest(file=f, algo="sha256"), character(1))
names(hashes) <- substring(files, nchar(system.file(package="fastRhockey"))+2)
ip <- installed.packages()
report <- list(R=as.character(getRversion()), packages=as.list(setNames(ip[,"Version"],ip[,"Package"])), observed_match=TRUE, package_file_sha256=as.list(hashes), session=capture.output(sessionInfo()))
baseline <- fromJSON("data/audit/fastrhockey-environment-audit-20261222.json")
same_named <- function(a,b) {
 a <- unlist(a); b <- unlist(b)
 !anyDuplicated(names(a)) && !anyDuplicated(names(b)) &&
 identical(a[order(names(a))],b[order(names(b))])
}
stopifnot(same_named(report$packages,baseline$packages))
stopifnot(same_named(report$package_file_sha256,baseline$package_file_sha256))
stopifnot(!same_named(list(a="1",b="2"),list(a="2",b="1")))
report$baseline_match <- TRUE
write_json(report,"environment-audit.json",auto_unbox=TRUE,pretty=TRUE)
cat(toJSON(report,auto_unbox=TRUE),"\n")
