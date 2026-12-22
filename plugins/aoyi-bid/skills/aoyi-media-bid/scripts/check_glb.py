#!/usr/bin/env python3
"""Read-only handover check for standalone GLB v2. Counts named groups in the active scene."""
import argparse
import json
import struct
import sys
from pathlib import Path

def check(value, message):
    if not value:
        raise ValueError(message)

def ref(items, index):
    check(type(index) is int and 0 <= index < len(items), '缺少对象或引用超界')
    return items[index]

def read_scene(path):
    size = path.stat().st_size
    with path.open('rb') as f:
        magic, version, length, length_json, tag = struct.unpack('<4sIIII', f.read(20))
        check((magic,version,length,tag) == (b'glTF',2,size,0x4E4F534A) and
              0 < length_json <= size-28 and length_json%4 == 0, 'GLB 2.0 文件头或文件长度有误')
        data = json.loads(f.read(length_json).decode('utf-8'))
        count, tag = struct.unpack('<II',f.read(8))
        check(tag == 0x004E4942 and count % 4 == 0 and count+f.tell()==size,
              '需要一个完整的内嵌二进制块')
    check(data['asset']['version']=='2.0' and len(data['buffers'])==1,'需要单缓冲区 GLB 2.0')
    buf = data['buffers'][0]
    check('uri' not in buf and 0 < buf['byteLength'] <= count <= buf['byteLength']+3, '缓冲区外链或长度异常')
    views = data['bufferViews']
    for view in views:
        offset = view.get('byteOffset',0)
        check(view['buffer']==0 and offset>=0 and view['byteLength']>0 and
              offset+view['byteLength']<=buf['byteLength'],'二进制数据区越界')
    for image in data.get('images',[]):
        check('uri' not in image and 'bufferView' in image,'请将贴图打包进 GLB')
        ref(views,image['bufferView'])
    return data

def audit(data, expected, minimum):
    scene = ref(data['scenes'], data.get('scene',0))
    nodes = data['nodes']
    pending = list(scene.get('nodes',[]))
    seen, cameras, geometric, traversal = set(), set(), set(), []
    while pending:
        i = pending.pop()
        node = ref(nodes,i)
        check(i not in seen,'场景节点重复或循环引用')
        seen.add(i)
        traversal.append(i)
        pending.extend(node.get('children',[]))
        if 'camera' in node:
            ref(data['cameras'],node['camera'])
            cameras.add(node['camera'])
        if 'mesh' in node:
            mesh = ref(data['meshes'],node['mesh'])
            check(mesh['primitives'],'存在空网格')
            for primitive in mesh['primitives']:
                pos = ref(data['accessors'],primitive['attributes']['POSITION'])
                check(pos['type']=='VEC3' and pos['count']>0,'缺少网格顶点')
            geometric.add(i)
    check(geometric,'当前场景没有网格')
    print(f"默认场景有 {len(geometric)} 个网格节点，{len(cameras)} 台相机。文件内嵌 {len(data.get('images',[]))} 张图像。")
    check(len(cameras)>=minimum,'相机数量不足')
    for i in reversed(traversal):
        if any(c in geometric for c in nodes[i].get('children',[])):
            geometric.add(i)
    for rule in expected:
        prefix,sep,num = rule.rpartition('=')
        check(sep and prefix.strip() and num.isdigit(),'格式应为 对象前缀=数量')
        ids = [i for i in traversal if nodes[i].get('name','').startswith(prefix)]
        names = [nodes[i]['name'] for i in ids]
        check(len(set(names))==len(names) and all(i in geometric for i in ids),
              prefix+' 存在重名或无几何的对象组')
        print(f'{prefix} {len(names)} 组，计划 {num} 组')
        check(len(names)==int(num),prefix+' 的组数和计划不符')
    print('结构与指定计数检查通过。仍须重开模型核视图、尺寸、通行、材质及实际可见性。')

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model',type=Path)
    parser.add_argument('--expect',action='append',default=[],help='按命名前缀核组数，可多次指定')
    parser.add_argument('--min-cameras',type=int,default=0)
    args = parser.parse_args()
    try:
        check(args.min_cameras>=0,'相机数不得为负数')
        audit(read_scene(args.model),args.expect,args.min_cameras)
    except (OSError,KeyError,ValueError,TypeError,AttributeError,struct.error) as exc:
        sys.exit('模型交付检查未通过。'+str(exc))
