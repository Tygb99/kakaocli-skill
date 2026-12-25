// clang++ -std=c++17 -Oz -fobjc-arc -framework Foundation -framework ApplicationServices kakao-click-watch.mm -o kakao-click-watch-native
// launchd가 직접 실행하고 비정상 종료 때만 다시 시작한다. 입력을 만들거나 키 내용을 읽지 않는다.
#import <ApplicationServices/ApplicationServices.h>
#import <Foundation/Foundation.h>
#include <cmath>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

static double now() { return NSDate.date.timeIntervalSince1970; }
static double since(CGEventType type) {
    return CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateCombinedSessionState, type);
}

static pid_t receiver(AXUIElementRef system, CGPoint p) {
    AXUIElementRef element = nullptr;
    if (!AXIsProcessTrusted() ||
        AXUIElementCopyElementAtPosition(system, p.x, p.y, &element) != kAXErrorSuccess || !element)
        return -1;
    pid_t pid = -1;
    auto result = AXUIElementGetPid(element, &pid);
    CFRelease(element);
    return result == kAXErrorSuccess ? pid : -1;
}

struct Snapshot {
    NSMutableArray *panels = [NSMutableArray array];
    bool blind = true, osk = false;
    NSString *top = nil, *recv = nil;
    int layer = -1;
    bool panel = false;

    Snapshot(AXUIElementRef system, bool clicked) {
        CGPoint point = CGPointZero;
        if (clicked) {
            if (auto event = CGEventCreate(nullptr)) {
                point = CGEventGetLocation(event);
                CFRelease(event);
            }
        }
        NSArray *windows = CFBridgingRelease(CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
        pid_t pid = clicked ? receiver(system, point) : -1;
        for (NSDictionary *w in windows) {
            NSString *owner = w[(__bridge NSString *)kCGWindowOwnerName] ?: @"?";
            int z = [w[(__bridge NSString *)kCGWindowLayer] intValue];
            // 권한이 제한되면 일부 시스템 창 이름만 남기도 한다.
            if (z != INT_MIN && ![owner isEqualToString:@"?"] && owner.length &&
                [w[(__bridge NSString *)kCGWindowOwnerPID] intValue] != getpid() &&
                (z == 0 || z == 101)) blind = false;
            bool keyboard = z == 101 && [owner hasPrefix:@"Assistive"];
            if (!keyboard && !clicked) continue;
            CGRect r;
            if (!CGRectMakeWithDictionaryRepresentation(
                    (__bridge CFDictionaryRef)w[(__bridge NSString *)kCGWindowBounds], &r)) continue;
            bool hit = clicked && CGRectContainsPoint(r, point);
            if (keyboard && r.size.width >= 300) {
                [panels addObject:@[@(r.origin.x), @(r.origin.y), @(r.size.width), @(r.size.height)]];
                osk |= hit;
            }
            if (!hit) continue;
            NSNumber *alpha = w[(__bridge NSString *)kCGWindowAlpha] ?: @1;
            if (!top && z != INT_MIN && z <= 1000 && alpha.doubleValue > 0) {
                top = owner;
                layer = z;
            }
            // 투명 덮개가 맨 위에 있어도 클릭을 실제로 받은 앱의 층을 따로 본다.
            if (!recv && pid > 0 && pid == [w[(__bridge NSString *)kCGWindowOwnerPID] intValue]) {
                recv = owner;
                panel = z != 0;
            }
        }
    }

    NSMutableDictionary *record(double t) const {
        NSMutableDictionary *rec = [@{@"t": @(std::round(t * 1000) / 1000), @"osk": @(osk),
            @"dock": @(layer != 0 && [top isEqualToString:@"Dock"]),
            @"top": top ?: @"?", @"layer": @(layer)} mutableCopy];
        if (recv) {
            rec[@"recv"] = recv;
            rec[@"panel"] = @(panel);
        }
        return rec;
    }
};

static void appendLog(NSString *path, NSDictionary *rec) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:rec options:0 error:nil];
    if (!data) return;
    const char *name = path.fileSystemRepresentation;
    struct stat st;
    if (stat(name, &st) == 0 && st.st_size > 2000000)
        rename(name, [path stringByAppendingString:@".1"].fileSystemRepresentation);
    if (FILE *f = fopen(name, "a")) {
        fwrite(data.bytes, 1, data.length, f);
        fputc('\n', f);
        fclose(f);
    }
}

int main() {
    @autoreleasepool {
        umask(0077);
        NSString *env = NSProcessInfo.processInfo.environment[@"KAKAO_CLICK_STATE"];
        NSString *path = (env.length ? env : @"~/.cache/kakaocli-skill/last-click.json").stringByExpandingTildeInPath;
        NSString *log = [path.stringByDeletingPathExtension stringByAppendingString:@".log"];
        [NSFileManager.defaultManager createDirectoryAtPath:path.stringByDeletingLastPathComponent
            withIntermediateDirectories:YES attributes:nil error:nil];
        int fd = open([path stringByAppendingString:@".lock"].fileSystemRepresentation, O_CREAT | O_RDWR, 0600);
        if (fd < 0 || flock(fd, LOCK_EX | LOCK_NB)) {
            if (fd < 0 || errno != EWOULDBLOCK) { perror("lock"); return 1; }
            printf("ALREADY_RUNNING %s\n", path.fileSystemRepresentation);
            return 0;
        }
        auto system = AXUIElementCreateSystemWide();
        AXUIElementSetMessagingTimeout(system, 0.3);
        const double start = now();
        double last = since(kCGEventLeftMouseDown), beat = 0;
        NSDictionary *click = nil;
        @autoreleasepool {
            NSData *data = [NSData dataWithContentsOfFile:path];
            id old = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:nil] : nil;
            id prev = [old isKindOfClass:NSDictionary.class] ? old[@"click"] : nil;
            if ([prev isKindOfClass:NSDictionary.class] && [prev[@"t"] isKindOfClass:NSNumber.class]
                && std::abs(start - last - [prev[@"t"] doubleValue]) <= 0.6) click = prev;
        }
        for (;;) {
            @autoreleasepool {
                double idle = since(kCGEventLeftMouseDown), timestamp = now();
                bool clicked = idle < last - 0.02;
                last = idle;
                if (clicked || timestamp - beat >= 1) {
                    Snapshot view(system, clicked);
                    NSMutableDictionary *rec = clicked ? view.record(timestamp - idle) : nil;
                    if (clicked) click = [rec copy];
                    if (view.blind) click = nil;
                    NSDictionary *state = @{@"v": @1, @"pid": @(getpid()), @"start": @(start),
                        @"beat": @(now()), @"blind": @(view.blind), @"panels": view.panels,
                        @"click": click ?: NSNull.null};
                    NSError *error = nil;
                    NSData *data = [NSJSONSerialization dataWithJSONObject:state options:0 error:&error];
                    if (![data writeToFile:path options:NSDataWritingAtomic error:&error]) {
                        fprintf(stderr, "state: %s\n", error.localizedDescription.UTF8String);
                        return 1;
                    }
                    if (!beat) {
                        printf("START pid=%d state=%s%s ax=%d\n", getpid(), path.fileSystemRepresentation,
                               view.blind ? " BLIND" : "", AXIsProcessTrusted());
                        fflush(stdout);
                    }
                    beat = now();
                    if (clicked) {
                        rec[@"key"] = @(std::round(since(kCGEventKeyDown) * 10) / 10);
                        rec[@"lag"] = @(std::round(idle * 100) / 100);
                        if (view.blind) rec[@"blind"] = @YES;
                        appendLog(log, rec);
                    }
                }
            }
            usleep(50000);
        }
    }
}
