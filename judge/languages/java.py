JAVA = {
    "filename": "Main.java",
    "compile": ["javac", "-J-Xmx512m", "-J-XX:+UseSerialGC", "-J-XX:TieredStopAtLevel=1", "-J-XX:-UsePerfData", "-encoding", "UTF-8", "Main.java"],
    # The JVM reserves far more virtual memory than it uses, so instead of an
    # address-space cap the heap is bounded with -Xmx and OutOfMemoryError is
    # reported as MLE. "{memory_mb}" is filled in per problem.
    "run": ["java", "-Xmx{memory_mb}m", "-Xss64m", "-XX:+UseSerialGC", "-XX:-UsePerfData", "-XX:TieredStopAtLevel=1", "-Djava.io.tmpdir=.", "Main"],
    # JVM start-up costs a few hundred ms of CPU before main() runs.
    "time_factor": 1.5,
    "time_extra_ms": 500,
    "cap_address_space": False,
}
