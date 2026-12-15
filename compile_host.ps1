$ErrorActionPreference='Stop'
gcc -std=c11 -Wall -Wextra -Werror -O2 -shared -static-libgcc host.c -o build/vis.dll
if ($LASTEXITCODE -ne 0) {throw "Host visibility build failed"}

