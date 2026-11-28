import sys
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

path=sys.argv[1]
want=set(sys.argv[2:])
with open(path,'rb') as f:
    elf=ELFFile(f)
    symtab=elf.get_section_by_name('.symtab') or elf.get_section_by_name('.dynsym')
    if symtab is None:
        raise SystemExit('no .symtab or .dynsym section found')
    text=elf.get_section_by_name('.text')
    base=text['sh_addr']; data=text.data()
    md=Cs(CS_ARCH_MIPS,CS_MODE_MIPS32+CS_MODE_LITTLE_ENDIAN)
    for sym in symtab.iter_symbols():
        name=sym.name
        if want and name not in want: continue
        if sym['st_info']['type']!='STT_FUNC': continue
        addr=sym['st_value']; size=sym['st_size']
        if not size: continue
        off=addr-base
        if off<0 or off>=len(data): continue
        print(f'\n### {name} {addr:#x} size {size:#x}')
        code=data[off:off+size]
        for ins in md.disasm(code,addr):
            print(f'{ins.address:08x}: {ins.mnemonic:10s} {ins.op_str}')
