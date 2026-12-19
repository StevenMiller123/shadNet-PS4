# SPDX-FileCopyrightText: Copyright 2026 shadPS4 Emulator Project
# SPDX-License-Identifier: GPL-2.0-or-later

"""Turns a create-fself PRX into one the PS5 will load as a native module.

The PS5 refuses native modules (EI_ABIVERSION 3) with a readable and executable segment:
    self_load_shared_object: !!! R+X segment in native prx
create-fself always folds the linker's read-only segment into the R+X .text segment. This script
takes the OELF it wrote, splits that segment back into an execute-only .text segment and a
read-only segment, sets EI_ABIVERSION, and writes the SELF again the same way create-fself does.

It also rewrites the module param into the PS5 layout. Without a PS5 SDK version in it, loading
fails with 0x80020063 (SCE_KERNEL_ERROR_ESDKVERSION). PS5 module params are 0x20 bytes:
    +0x00 u64 size (0x20)
    +0x08 u64 magic 0x13C13F4BF with version 3 in its upper 32 bits (create-fself/GoldHEN use 1)
    +0x10 u32 PS4 SDK version
    +0x14 u32 PS5 SDK version
    +0x18 u64 1

The linker's read-only segment must start on a 0x4000 page (cmake/link_ps5.x does this).

Before changing anything, the SELF is rebuilt from the unchanged OELF and compared with
create-fself's output, so a change in create-fself's format fails the build instead of
producing a broken module.

Usage: make_ps5_prx.py <in.elf> <in.oelf> <in.prx> <out.oelf> <out.prx> <abi version>
                       <ps4 sdk version> <ps5 sdk version>
  in.elf   ELF from ld.lld, used to find where the read-only segment starts
  in.oelf  OELF from create-fself
  in.prx   SELF from create-fself, made from in.oelf
"""

import hashlib
import struct
import sys

ELF_MAGIC = b"\x7fELF"
ELF_HEADER_SIZE = 0x40
PHDR_SIZE = 0x38
EI_ABIVERSION = 8

PT_LOAD = 1
PT_SCE_RELRO = 0x61000010
PT_SCE_DYNLIBDATA = 0x61000000
PT_SCE_MODULE_PARAM = 0x61000002
PF_X = 1
PF_W = 2
PF_R = 4

PAGE_SIZE = 0x4000

MODULE_PARAM_MAGIC = 0x13C13F4BF
MODULE_PARAM_SIZE_PS4 = 0x18
MODULE_PARAM_SIZE_PS5 = 0x20
MODULE_PARAM_VERSION_PS5 = 3

# Values from create-fself's pkg/fself (Constants.go and FSELF.go).
SELF_MAGIC = 0x1D3D154F
SELF_HEADER_SIZE = 0x20
SELF_ENTRY_SIZE = 0x20
SELF_EXTENDED_INFO_SIZE = 0x40
SELF_NPDRM_BLOCK_SIZE = 0x30
SELF_META_BLOCK_SIZE = 0x50
SELF_META_FOOTER_SIZE = 0x50
SELF_META_DATA_BLOCK_SIZE = 0x20
SELF_SIGNATURE_SIZE = 0x100
SELF_BLOCK_SIZE = 0x4000
SELF_CONTROL_BLOCK_TYPE_NPDRM = 3
SELF_PROP_SIGNED = 2
SELF_PROP_HAS_BLOCKS = 11
SELF_PROP_BLOCK_SIZE = 12
SELF_PROP_HAS_DIGESTS = 16
SELF_PROP_SEGMENT_INDEX = 20


def fail(message):
    sys.exit(f"make_ps5_prx: {message}")


def align(value, alignment):
    return (value + alignment - 1) & ~(alignment - 1)


class Phdr:
    FORMAT = "<IIQQQQQQ"

    def __init__(self, raw):
        (self.type, self.flags, self.offset, self.vaddr, self.paddr,
         self.filesz, self.memsz, self.align) = struct.unpack(self.FORMAT, raw)

    def pack(self):
        return struct.pack(self.FORMAT, self.type, self.flags, self.offset, self.vaddr,
                           self.paddr, self.filesz, self.memsz, self.align)


def read_phdrs(elf, name):
    if elf[:4] != ELF_MAGIC:
        fail(f"{name} is not an ELF")
    phoff = struct.unpack_from("<Q", elf, 0x20)[0]
    phentsize, phnum = struct.unpack_from("<HH", elf, 0x36)
    if phentsize != PHDR_SIZE:
        fail(f"{name} has program header size {phentsize:#x}, expected {PHDR_SIZE:#x}")
    return phoff, [Phdr(elf[phoff + i * PHDR_SIZE:phoff + (i + 1) * PHDR_SIZE])
                   for i in range(phnum)]


def self_segments(phdrs):
    """Indices of the program headers that create-fself writes as SELF segments."""
    return [i for i, p in enumerate(phdrs)
            if p.type in (PT_LOAD, PT_SCE_RELRO, PT_SCE_DYNLIBDATA)]


def build_self(oelf, paid, ptype, app_version, fw_version, signature):
    """Writes a SELF for an OELF the same way create-fself's CreateFSELF does."""
    _, phdrs = read_phdrs(oelf, "OELF")
    segments = self_segments(phdrs)
    num_entries = len(segments) * 2

    header_size = SELF_HEADER_SIZE + num_entries * SELF_ENTRY_SIZE
    header_size += ELF_HEADER_SIZE + len(phdrs) * PHDR_SIZE
    header_size = align(header_size, 0x10)
    ext_info_offset = header_size
    header_size += SELF_EXTENDED_INFO_SIZE + SELF_NPDRM_BLOCK_SIZE
    meta_size = num_entries * SELF_META_BLOCK_SIZE + SELF_META_FOOTER_SIZE + SELF_SIGNATURE_SIZE

    # Each segment gets a meta entry (null digests) and a data entry (the segment's bytes).
    entries = []
    blobs = []
    offset = header_size + meta_size
    block_size_bits = SELF_BLOCK_SIZE.bit_length() - 1 - 12
    for entry_index, phdr_index in zip(range(0, num_entries, 2), segments):
        phdr = phdrs[phdr_index]
        meta = bytes(SELF_META_DATA_BLOCK_SIZE * (align(phdr.filesz, SELF_BLOCK_SIZE) // SELF_BLOCK_SIZE))
        props = (1 << SELF_PROP_SIGNED) | (1 << SELF_PROP_HAS_DIGESTS)
        props |= ((entry_index + 1) & 0xFFFF) << SELF_PROP_SEGMENT_INDEX
        entries.append(struct.pack("<QQQQ", props, offset, len(meta), len(meta)))
        blobs.append((offset, meta))
        offset = align(offset + len(meta), 0x10)

        data = oelf[phdr.offset:phdr.offset + phdr.filesz]
        if len(data) != phdr.filesz:
            fail(f"OELF segment {phdr_index} runs past the end of the file")
        props = (1 << SELF_PROP_SIGNED) | (1 << SELF_PROP_HAS_BLOCKS)
        props |= (block_size_bits & 0xF) << SELF_PROP_BLOCK_SIZE
        props |= (phdr_index & 0xFFFF) << SELF_PROP_SEGMENT_INDEX
        entries.append(struct.pack("<QQQQ", props, offset, len(data), len(data)))
        blobs.append((offset, data))
        offset = align(offset + len(data), 0x10)

    signed_block_count = 2
    flags = 0x2 | ((signed_block_count & 0x7) << 4)
    out = bytearray(struct.pack("<IBBBBIHHQHH", SELF_MAGIC, 0, 1, 1, 0x12, 0x101,
                                header_size, meta_size, offset, num_entries, flags))
    out += bytes(align(len(out), 0x10) - len(out))
    out += b"".join(entries)
    out += oelf[:ELF_HEADER_SIZE]
    out += b"".join(p.pack() for p in phdrs)
    out += bytes(align(len(out), 0x10) - len(out))
    if len(out) != ext_info_offset:
        fail("extended info offset does not match create-fself's layout")
    out += struct.pack("<QQQQ", paid, ptype, app_version, fw_version)
    out += hashlib.sha256(oelf).digest()
    out += struct.pack("<H", SELF_CONTROL_BLOCK_TYPE_NPDRM) + bytes(SELF_NPDRM_BLOCK_SIZE - 2)
    out += bytes(num_entries * SELF_META_BLOCK_SIZE)
    out += bytes(0x30) + struct.pack("<I", 0x10000) + bytes(0x1C)
    out += signature
    if len(out) != header_size + meta_size:
        fail("SELF header size does not match create-fself's layout")

    for blob_offset, blob in blobs:
        end = blob_offset + len(blob)
        if len(out) < end:
            out += bytes(end - len(out))
        out[blob_offset:end] = blob
    return bytes(out)


def read_self_params(prx, oelf):
    """Reads the create-fself arguments (paid, type, versions, signature) back out of its SELF."""
    if struct.unpack_from("<I", prx, 0)[0] != SELF_MAGIC:
        fail("input PRX is not a SELF")
    _, phdrs = read_phdrs(oelf, "OELF")
    num_entries = struct.unpack_from("<H", prx, 0x18)[0]
    ext_info_offset = align(SELF_HEADER_SIZE + num_entries * SELF_ENTRY_SIZE
                            + ELF_HEADER_SIZE + len(phdrs) * PHDR_SIZE, 0x10)
    paid, ptype, app_version, fw_version = struct.unpack_from("<QQQQ", prx, ext_info_offset)
    header_size = ext_info_offset + SELF_EXTENDED_INFO_SIZE + SELF_NPDRM_BLOCK_SIZE
    sig_offset = header_size + num_entries * SELF_META_BLOCK_SIZE + SELF_META_FOOTER_SIZE
    signature = prx[sig_offset:sig_offset + SELF_SIGNATURE_SIZE]
    return paid, ptype, app_version, fw_version, signature


def split_text_segment(elf, oelf, abi_version):
    """Returns a copy of the OELF with .text execute-only and the read-only data in its own segment."""
    _, elf_phdrs = read_phdrs(elf, "ELF")
    ro_loads = [p for p in elf_phdrs if p.type == PT_LOAD and p.flags == PF_R]
    if len(ro_loads) != 1:
        fail(f"ELF has {len(ro_loads)} read-only PT_LOAD segments, expected 1")
    ro = ro_loads[0]
    if ro.vaddr % PAGE_SIZE or ro.offset % PAGE_SIZE:
        fail(f"ELF read-only segment starts at {ro.vaddr:#x} (file {ro.offset:#x}), "
             f"which is not {PAGE_SIZE:#x} aligned")

    phoff, phdrs = read_phdrs(oelf, "OELF")
    text_indices = [i for i, p in enumerate(phdrs) if p.type == PT_LOAD and p.flags == PF_R | PF_X]
    if len(text_indices) != 1:
        fail(f"OELF has {len(text_indices)} R+X PT_LOAD segments, expected 1")
    text_index = text_indices[0]
    text = phdrs[text_index]
    if [p for p in phdrs if p.flags & PF_X and p is not text]:
        fail("OELF has more than one executable segment")
    if text.filesz != text.memsz:
        fail("OELF .text segment has memsz != filesz")
    if not text.vaddr < ro.vaddr < text.vaddr + text.memsz:
        fail("ELF read-only segment is not inside the OELF's .text segment")
    split = ro.vaddr - text.vaddr

    # create-fself copies segment data unchanged; check the read-only data is where the ELF has it.
    oelf_ro = oelf[text.offset + split:text.offset + split + ro.filesz]
    if oelf_ro != elf[ro.offset:ro.offset + ro.filesz]:
        fail("OELF read-only data differs from the ELF's read-only segment")

    # The new program header goes after the existing ones, which must not run into anything.
    new_table_end = phoff + (len(phdrs) + 1) * PHDR_SIZE
    first_data = min(p.offset for p in phdrs if p.filesz)
    if new_table_end > first_data:
        fail("no room for another program header before the first segment")
    # create-fself writes its smaller table over ld.lld's, so this can still hold one of the ELF's
    # program headers that it dropped (PT_GNU_STACK). Anything else would be overwritten data.
    after_table = oelf[phoff + len(phdrs) * PHDR_SIZE:new_table_end]
    if any(after_table) and after_table not in [p.pack() for p in elf_phdrs]:
        fail("bytes after the program header table are in use")

    ro_phdr = Phdr(text.pack())
    ro_phdr.flags = PF_R
    ro_phdr.offset = text.offset + split
    ro_phdr.vaddr = text.vaddr + split
    ro_phdr.paddr = text.paddr + split
    ro_phdr.filesz = ro_phdr.memsz = text.filesz - split
    text.flags = PF_X
    text.filesz = text.memsz = split
    phdrs.insert(text_index + 1, ro_phdr)

    out = bytearray(oelf)
    out[EI_ABIVERSION] = abi_version
    struct.pack_into("<H", out, 0x38, len(phdrs))
    out[phoff:new_table_end] = b"".join(p.pack() for p in phdrs)
    return bytes(out)


def rewrite_module_param(oelf, ps4_sdk_version, ps5_sdk_version):
    """Returns a copy of the OELF with its module param in the PS5 layout."""
    _, phdrs = read_phdrs(oelf, "OELF")
    params = [p for p in phdrs if p.type == PT_SCE_MODULE_PARAM]
    if len(params) != 1:
        fail(f"OELF has {len(params)} module param segments, expected 1")
    param = params[0]
    if param.filesz != MODULE_PARAM_SIZE_PS4 or param.memsz != MODULE_PARAM_SIZE_PS4:
        fail(f"module param is {param.filesz:#x} bytes, expected {MODULE_PARAM_SIZE_PS4:#x}")
    size, magic = struct.unpack_from("<QQ", oelf, param.offset)
    if size != MODULE_PARAM_SIZE_PS4 or magic & 0xFFFFFFFF != MODULE_PARAM_MAGIC & 0xFFFFFFFF:
        fail("module param does not have the expected size and magic")

    # The PS5 layout is 8 bytes longer; they must be padding inside the loaded data.
    grow_start = param.offset + MODULE_PARAM_SIZE_PS4
    grow_end = param.offset + MODULE_PARAM_SIZE_PS5
    if any(oelf[grow_start:grow_end]):
        fail("the bytes after the module param are in use")
    if not any(p.type == PT_LOAD and p.offset <= param.offset and grow_end <= p.offset + p.filesz
               for p in phdrs):
        fail("the PS5 module param would not fit in a loaded segment")
    shoff = struct.unpack_from("<Q", oelf, 0x28)[0]
    shentsize, shnum = struct.unpack_from("<HH", oelf, 0x3A)
    param_section = None
    for i in range(shnum):
        sh_offset, sh_size = struct.unpack_from("<QQ", oelf, shoff + i * shentsize + 0x18)
        if sh_offset == param.offset and sh_size == MODULE_PARAM_SIZE_PS4:
            param_section = shoff + i * shentsize
        elif sh_size and grow_start < sh_offset + sh_size and sh_offset < grow_end:
            fail("a section overlaps the bytes after the module param")

    out = bytearray(oelf)
    struct.pack_into("<QQIIQ", out, param.offset, MODULE_PARAM_SIZE_PS5,
                     (MODULE_PARAM_VERSION_PS5 << 32) | (MODULE_PARAM_MAGIC & 0xFFFFFFFF),
                     ps4_sdk_version, ps5_sdk_version, 1)
    param.filesz = param.memsz = MODULE_PARAM_SIZE_PS5
    phoff = struct.unpack_from("<Q", oelf, 0x20)[0]
    out[phoff:phoff + len(phdrs) * PHDR_SIZE] = b"".join(p.pack() for p in phdrs)
    if param_section is not None:
        struct.pack_into("<Q", out, param_section + 0x20, MODULE_PARAM_SIZE_PS5)
    return bytes(out)


def parse_u32(text, name):
    value = int(text, 0)
    if not 0 <= value <= 0xFFFFFFFF:
        fail(f"{name} {text} does not fit in 32 bits")
    return value


def main():
    if len(sys.argv) != 9:
        sys.exit(__doc__)
    (elf_path, oelf_path, prx_path, out_oelf_path, out_prx_path, abi_arg,
     ps4_sdk_arg, ps5_sdk_arg) = sys.argv[1:]
    abi_version = int(abi_arg, 0)
    ps4_sdk_version = parse_u32(ps4_sdk_arg, "PS4 SDK version")
    ps5_sdk_version = parse_u32(ps5_sdk_arg, "PS5 SDK version")
    if not 0 <= abi_version <= 0xFF:
        fail(f"ABI version {abi_version} does not fit in a byte")

    with open(elf_path, "rb") as f:
        elf = f.read()
    with open(oelf_path, "rb") as f:
        oelf = f.read()
    with open(prx_path, "rb") as f:
        prx = f.read()

    params = read_self_params(prx, oelf)
    if build_self(oelf, *params) != prx:
        fail("rebuilding create-fself's SELF did not give the same bytes; its format has changed")

    new_oelf = split_text_segment(elf, oelf, abi_version)
    new_oelf = rewrite_module_param(new_oelf, ps4_sdk_version, ps5_sdk_version)
    new_prx = build_self(new_oelf, *params)

    with open(out_oelf_path, "wb") as f:
        f.write(new_oelf)
    with open(out_prx_path, "wb") as f:
        f.write(new_prx)


if __name__ == "__main__":
    main()
