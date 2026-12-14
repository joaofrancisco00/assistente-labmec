# TPZStack — API card

Generated from `Util/pzstack.h` — do not edit by hand.

Include: `"pzstack.h"` (in C++ code: `#include "pzstack.h"`)

Public methods (exact declarations from the header):
- `T & Peek() const`
- `TPZStack()`
- `TPZStack(int nel, const T Object) : TPZManVector<T,NumExtAlloc>(nel,Object)`
- `void Push(const T object)`
- `void push_back(const T object)`
- `T Pop()`
- `operator T*() const`

Does NOT exist (common mistakes):
- Growable vector (`#include "pzstack.h"`), derived from `TPZManVector`: `TPZStack<int> st; st.Push(1); st.push_back(2); st.Peek()` (last element, by reference), `st.Pop()` (removes and returns it), `st.NElements()`. Used for output lists such as `TPZStack<TPZGeoEl*> sons; gel->Divide(sons);`.
