# TPZLogger — API card

Generated from `Util/pzlog.h` — do not edit by hand.

Include: `"pzlog.h"` (in C++ code: `#include "pzlog.h"`)

Public methods (exact declarations from the header):
- `void LogPzDebugImpl(TPZLogger lg, std::string msg, [[maybe_unused]] const char *funcName, [[maybe_unused]] const char *fileName, [[maybe_unused]] const std::size_t lineN)`
- `void LogPzInfoImpl(TPZLogger lg, std::string msg, [[maybe_unused]] const char *funcName, [[maybe_unused]] const char *fileName, [[maybe_unused]] const std::size_t lineN)`
- `void LogPzWarnImpl(TPZLogger lg, std::string msg, [[maybe_unused]] const char *funcName, [[maybe_unused]] const char *fileName, [[maybe_unused]] const std::size_t lineN)`
- `void LogPzErrorImpl(TPZLogger lg, std::string msg, [[maybe_unused]] const char *funcName, [[maybe_unused]] const char *fileName, [[maybe_unused]] const std::size_t lineN)`
- `void LogPzFatalImpl(TPZLogger lg, std::string msg, [[maybe_unused]] const char *funcName, [[maybe_unused]] const char *fileName, [[maybe_unused]] const std::size_t lineN)`

Does NOT exist (common mistakes):
- `pzlog.h` exists in EVERY NeoPZ build: include it unconditionally (`#include "pzlog.h"`), never inside `#ifdef PZ_LOG`. `PZ_LOG` is defined in `pz_config.h`, which `pzlog.h` itself includes, so `#ifdef PZ_LOG` before that include is always false and logging never turns on.
- Only the `TPZLogger` class and the `LOGPZ_DEBUG`/`LOGPZ_INFO` macros depend on the build (`-DUSING_LOG4CXX=ON` defines `PZ_LOG`): put the logger declaration, `TPZLogger::InitializePZLOG()` and those calls inside `#ifdef PZ_LOG ... #endif`. `LOGPZ_WARN`/`LOGPZ_ERROR`/`LOGPZ_FATAL` exist in both builds.
- `TPZLogger()` (default constructor) does NOT exist: `TPZLogger logger("myapp.solver");`. Test `logger.isDebugEnabled()` before building the message.
