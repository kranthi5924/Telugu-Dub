set -eu
for lib in kernel32 user32; do
  awk 'NR>2{print ".globl "$1"\n"$1": ret"}' "$lib.def" |as --64 -o stub.o
  objcopy -O pe-x86-64 stub.o win.o
  ld -mi386pep --dll --out-implib "$lib.a" "$lib.def" win.o -o stub.dll
done
gcc -S -Os -fshort-wchar -mabi=ms -mno-red-zone -ffreestanding -fno-stack-protector -fno-asynchronous-unwind-tables -fno-ident -fno-pic -fno-pie -mcmodel=large launcher.c -o launch.s
python coff.py
ld -mi386pep -e start --subsystem console --dynamicbase --nxcompat --no-insert-timestamp -s -o ../Setup.exe launcher.obj kernel32.a user32.a
