# TPZVec — API card

Generated from `Util/pzvec.h` — do not edit by hand.

Include: `"pzvec.h"` (in C++ code: `#include "pzvec.h"`)

Public methods (exact declarations from the header):
- `TPZVec()`
- `explicit TPZVec(const int64_t size)`
- `TPZVec(const int64_t size, const T& copy)`
- `TPZVec(const std::initializer_list<T>& list)`
- `TPZVec(const TPZVec<T> &copy)`
- `TPZVec(TPZVec<T> &&rval)`
- `virtual ~TPZVec()`
- `TPZVec<T> &operator=(const TPZVec<T> &copy)`
- `TPZVec<T> &operator=(TPZVec<T> &&rval)`
- `void ReallocForNuma()`
- `TPZVec<T> &operator=(const std::initializer_list<T> &list)`
- `TPZVec<T>& operator=(const T& a)`
- `T& operator[]( const int index ) const`
- `T& operator[]( const unsigned int index ) const`
- `T& operator[]( const int64_t index ) const`
- `template <class T2> T *begin() const`
- `T *&begin()`
- `T *end() const`
- `void Fill(const T& copy, const int64_t from=0, const int64_t numelem=-1)`
- `inline int64_t NElements() const`
- `inline int64_t NAlloc() const`
- `inline int64_t size() const`
- `virtual void Resize(const int64_t newsize,const T& object)`
- `virtual void Resize(const int64_t newsize)`
- `virtual void resize(const int64_t newsize)`
- `void Print(std::ostream &out = std::cout)`
- `virtual void clear()`
- `void push_back(const T& v)`
- `void push_back(T&& v)`
- `iterator insert(iterator pos, const T&v)`

Does NOT exist (common mistakes):
- Base of `TPZManVector` and `TPZStack` (`#include "pzvec.h"`). Size: `v.NElements()` or `v.size()`. Element access `v[i]` (no `at`). Range-for works: `for (REAL x : v)`. Grow/shrink: `v.Resize(n)`, `v.Resize(n, value)` or `v.resize(n)` (lower-case `resize` takes ONE argument only). Fill: `v.Fill(value)`. It also has `push_back`, `clear` and `insert(iterator, value)`. `assign`, `emplace_back`, `erase`, `empty`, `data`, `at`, `reserve` do NOT exist.
- Use `TPZVec<T> &` for function parameters and `TPZManVector<T, N>` for local storage (`TPZManVector<REAL, 3> x(3, 0.);`). `TPZStack<T>` adds `Push(obj)`, `Pop()` and `Peek()` (`#include "pzstack.h"`).
