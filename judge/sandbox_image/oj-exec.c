/*
 * oj-exec: run a program as a fresh child and report only *its* resource usage.
 *
 * The Python runner applies rlimits/Landlock and then execs this helper. A
 * process's peak-RSS counter survives exec(), so measuring the program directly
 * would include the Python runner's own ~12 MB. Forking from this tiny helper
 * gives the program a clean counter.
 *
 * Usage: oj-exec <stats-fd> <program> [args...]
 * Writes "<wait-status> <user_us> <sys_us> <maxrss_kb>\n" to <stats-fd>.
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "usage: oj-exec <stats-fd> <program> [args...]\n");
        return 125;
    }
    int stats_fd = atoi(argv[1]);
    pid_t pid = fork();
    if (pid < 0) {
        perror("oj-exec: fork");
        return 125;
    }
    if (pid == 0) {
        close(stats_fd);
        execvp(argv[2], &argv[2]);
        fprintf(stderr, "oj-exec: cannot execute %s: %s\n", argv[2], strerror(errno));
        _exit(127);
    }
    int status = 0;
    struct rusage usage;
    while (wait4(pid, &status, 0, &usage) < 0) {
        if (errno != EINTR) {
            perror("oj-exec: wait4");
            return 125;
        }
    }
    dprintf(stats_fd, "%d %ld %ld %ld\n", status,
            (long)usage.ru_utime.tv_sec * 1000000L + usage.ru_utime.tv_usec,
            (long)usage.ru_stime.tv_sec * 1000000L + usage.ru_stime.tv_usec,
            usage.ru_maxrss);
    close(stats_fd);
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    return 128 + WTERMSIG(status);
}
