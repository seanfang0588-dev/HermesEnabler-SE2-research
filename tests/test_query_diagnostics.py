"""Run the production query function with offline MCM substitutes, never dlopen MCM."""
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

HARNESS = r'''
#import <Foundation/Foundation.h>
#include <stdint.h>
#include <errno.h>
#include <string.h>

static NSString *captured;
static int calls, mode;
static uint64_t seenFlags;
static void *create(void) { return (void *)1; }
static void set64(void *q, uint64_t v) { (void)q; (void)v; }
static void flags(void *q, uint64_t v) { (void)q; seenFlags=v; }
static void ids(void *q, xpc_object_t v) { (void)q; (void)v; }
static void domain(void *q, const char *v) { (void)q; (void)v; }
static void *result(void *q) { (void)q; return (void *)2; }
static const char *path(void *q) { (void)q; return "/offline/fixture"; }
static char *token(void *q) { (void)q; return mode==0 ? NULL : strdup(mode==4 ? "" : "SECRET-TOKEN-NOT-FOR-LOGS"); }
static int64_t consume(const char *t) {
    (void)t; calls++;
    if (mode==2 || mode==4) { errno=EPERM; return -1; }
    if (mode==7) { errno=EACCES; return -5; }
    if (mode==6) return -1; // no errno set: cannot infer an OS denial reason
    return mode==3 ? 0 : 42;
}
static void releaseQuery(void *q) { (void)q; }
static xpc_object_t strcreate(const char *s) { (void)s; return (id)[NSObject new]; }
static void (*p_xpc_release)(xpc_object_t) = NULL;
static xpc_object_t (*p_xpc_string_create)(const char *) = strcreate;
static struct {
    void *(*create)(void);
    void (*set_class)(void *, uint64_t);
    void (*set_group_ids)(void *, xpc_object_t);
    void (*set_ids)(void *, xpc_object_t);
    void (*set_part)(void *, uint64_t);
    void (*set_domain)(void *, const char *);
    void (*set_flags)(void *, uint64_t);
    void *(*get_one)(void *);
    const char *(*get_path)(void *);
    char *(*copy_token)(void *);
    int64_t (*consume)(const char *);
    void (*query_free)(void *);
} g = {create,set64,ids,ids,set64,domain,flags,result,path,token,consume,releaseQuery};
static void BQLog(NSString *fmt, ...) {
    va_list ap; va_start(ap,fmt);
    captured=[[NSString alloc] initWithFormat:fmt arguments:ap]; va_end(ap);
}
static void bq_log_query_error(void *q, NSString *s) { (void)q; (void)s; }
/* PRODUCTION_QUERY */
int main(int argc, const char **argv) {
    @autoreleasepool {
        mode=argc>1 ? atoi(argv[1]) : 0;
        if (mode==1) g.consume=NULL;
        if (mode==5) g.set_flags=NULL;
        errno=EIO; // stale errno must not be attributed to consume
        NSString *out=nil;
        int64_t h=bq_query_escape(7,@"group.offline.fixture",YES,3,@"",0x0800000000ULL,@"offline",&out);
        printf("legacy_handle=%lld calls=%d seen_flags=0x%016llx out=%s\n%s\n",
            (long long)h,calls,(unsigned long long)seenFlags,out?"set":"unset",captured.UTF8String);
    }
}
'''


class QueryDiagnosticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Compile the actual production function, rather than a reimplementation.
        source = (ROOT / 'HermesEnabler2/BQCore.m').read_text()
        start = source.index('static int64_t bq_query_escape(')
        end = source.index('\n// Class 2', start)
        cls.temp = tempfile.TemporaryDirectory(prefix='bq-offline-')
        cls.binary = pathlib.Path(cls.temp.name) / 'query-test'
        harness = pathlib.Path(cls.temp.name) / 'query-test.m'
        harness.write_text(HARNESS.replace('/* PRODUCTION_QUERY */', source[start:end]))
        subprocess.run(['clang', '-Wall', '-Wextra', '-Werror', '-fobjc-arc',
                        '-framework', 'Foundation', '-I', str(ROOT / 'HermesEnabler2'),
                        str(harness), '-o', str(cls.binary)], check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def output(self, mode):
        out = subprocess.check_output([str(self.binary), str(mode)], text=True)
        self.assertNotIn('SECRET-TOKEN-NOT-FOR-LOGS', out)
        return out

    def test_no_token_is_not_a_consume_failure(self):
        out = self.output(0)
        for item in ['token_state=missing', 'consume_called=NO', 'consume_result=not_run', 'outcome=no_token', 'legacy_handle=-5 calls=0']:
            self.assertIn(item, out)

    def test_existing_token_without_consumer_is_not_run(self):
        out = self.output(1)
        for item in ['token_state=present', 'consume_called=NO', 'consume_result=not_run', 'outcome=consume_unavailable', 'legacy_handle=-5 calls=0']:
            self.assertIn(item, out)

    def test_called_consumer_failure_records_real_result_and_errno(self):
        out = self.output(2)
        for item in ['consume_called=YES', 'consume_result=-1', 'consume_errno=1', 'outcome=consume_failed', 'legacy_handle=-1 calls=1']:
            self.assertIn(item, out)

    def test_zero_handle_is_success_but_does_not_claim_write_access(self):
        out = self.output(3)
        for item in ['consume_called=YES', 'consume_result=0', 'outcome=consumed', 'write_access=unverified', 'legacy_handle=0 calls=1', 'out=set']:
            self.assertIn(item, out)
        self.assertNotIn('consume_errno=5', out)

    def test_real_minus_five_result_is_distinct_from_not_run_sentinel(self):
        out = self.output(7)
        for item in ['consume_called=YES', 'consume_result=-5', 'consume_errno=13', 'outcome=consume_failed', 'legacy_handle=-5 calls=1']:
            self.assertIn(item, out)

    def test_empty_token_is_explicit_without_changing_legacy_call_behavior(self):
        out = self.output(4)
        for item in ['token_state=empty', 'consume_called=YES', 'outcome=consume_failed', 'calls=1']:
            self.assertIn(item, out)

    def test_flags_are_reported_as_applied_only_when_setter_runs(self):
        for mode, applied, seen in [(3, 'YES', '0x0000000800000000'), (5, 'NO', '0x0000000000000000')]:
            out = self.output(mode)
            for item in ['flags=0x0000000800000000', 'flags_applied='+applied, 'seen_flags='+seen, 'identifier_api=group_ids']:
                self.assertIn(item, out)

    def test_failed_consume_without_errno_does_not_reuse_stale_errno(self):
        out = self.output(6)
        for item in ['consume_called=YES', 'consume_result=-1', 'consume_errno=0', 'outcome=consume_failed']:
            self.assertIn(item, out)
        self.assertNotIn('consume_errno=5', out)


if __name__ == '__main__':
    unittest.main(verbosity=2)
