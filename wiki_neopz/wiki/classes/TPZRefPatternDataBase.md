# TPZRefPatternDataBase — API card

Generated from `Refine/TPZRefPatternDataBase.h` — do not edit by hand.

Include: `"TPZRefPatternDataBase.h"` (in C++ code: `#include "TPZRefPatternDataBase.h"`)

Public methods (exact declarations from the header):
- `TPZRefPatternDataBase()`
- `~TPZRefPatternDataBase()`
- `int ReturnUniqueId()`
- `void ReadRefPatternDBase(const std::string &filename)`
- `void ReadRefPatternDBase(std::ifstream &filein)`
- `void WriteRefPatternDBase(std::ofstream &fileout)`
- `TPZAutoPointer<TPZRefPattern> GetUniformRefPattern(MElementType type)`
- `void InitializeUniformRefPattern(MElementType elType)`
- `void InitializeRefPatterns(int maxdim = 3)`
- `int ImportRefPatterns(std::string &Path, int maxdim = 3)`
- `void InitializeAllUniformRefPatterns(int maxd = 3)`
- `void InsertRefPattern(TPZAutoPointer<TPZRefPattern> & refpat)`
- `TPZAutoPointer<TPZRefPattern> FindRefPattern(TPZAutoPointer<TPZRefPattern> & refpat)`
- `TPZAutoPointer<TPZRefPattern> FindRefPattern(int id)`
- `TPZAutoPointer<TPZRefPattern> FindRefPattern(std::string name)`
- `const std::list< TPZAutoPointer<TPZRefPattern> > &RefPatternList(MElementType eltype)`
- `int NRefPatterns()`
- `void Print(std::ostream &out = std::cout)`
- `void clear()`

Does NOT exist (common mistakes):
- Global object `gRefDBase` (`#include "TPZRefPatternDataBase.h"`). Before dividing elements with refinement patterns, register the uniform pattern of each element type used: `gRefDBase.InitializeUniformRefPattern(EQuadrilateral);` (or `ETriangle`, `ECube`, `ETetraedro`, `EOned`...), or all at once with `gRefDBase.InitializeAllUniformRefPatterns();`. Then `TPZStack<TPZGeoEl*> sons; gel->Divide(sons);` splits a quadrilateral into 4 sons.
