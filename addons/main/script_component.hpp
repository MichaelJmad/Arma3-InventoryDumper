#define COMPONENT main
#define PREFIX ivn_dumper

// Minimal macro definitions to avoid build dependency on CBA headers
#define DOUBLES(var1,var2) ##var1##_##var2
#define TRIPLES(var1,var2,var3) ##var1##_##var2##_##var3
#define QUOTE(var1) #var1

#define GVAR(var1) DOUBLES(PREFIX,var1)
#define QGVAR(var1) QUOTE(GVAR(var1))
#define FUNC(var1) TRIPLES(PREFIX,fnc,var1)
#define QFUNC(var1) QUOTE(FUNC(var1))