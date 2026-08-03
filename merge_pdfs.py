import os
from pathlib import Path

try:
    import pymupdf
except ImportError:
    print("需要安装依赖包:")
    print("pip install PyMuPDF")
    exit(1)


PDF_DIR = 'pdf_attachments'


def merge_pdfs_to_file(pdf_paths, output_path):
    """
    将多个PDF合并到一个文件中
    每2个PDF占一个页面，如果是奇数个，最后一个单独占据一个页面的上半部分
    保持原始PDF的大小（不缩放）
    """
    try:
        result_doc = pymupdf.open()
        
        # 两两处理PDF
        for i in range(0, len(pdf_paths), 2):
            # 打开第一个PDF
            doc1 = pymupdf.open(pdf_paths[i])
            page1 = doc1[0]
            rect1 = page1.rect
            
            # 初始化页面尺寸（使用第一个PDF的宽度）
            page_width = rect1.width
            
            if i + 1 < len(pdf_paths):
                # 有配对的第二个PDF
                doc2 = pymupdf.open(pdf_paths[i + 1])
                page2 = doc2[0]
                rect2 = page2.rect
                
                # 新页面：高度为两个PDF之和 + 间距，宽度为较大者
                spacing = 36  # 间距
                page_width = max(rect1.width, rect2.width)
                page_height = rect1.height + rect2.height + spacing
                
                # 创建新页面
                new_page = result_doc.new_page(width=page_width, height=page_height)
                
                # 在新页面上放置两个PDF（不缩放）
                # 第一个PDF放在上方
                target_rect1 = pymupdf.Rect(0, 0, rect1.width, rect1.height)
                new_page.show_pdf_page(target_rect1, doc1, 0)
                
                # 第二个PDF放在下方
                y_offset = rect1.height + spacing
                target_rect2 = pymupdf.Rect(0, y_offset, rect2.width, y_offset + rect2.height)
                new_page.show_pdf_page(target_rect2, doc2, 0)
                
                doc2.close()
                print(f"  ✓ 页面 {len(result_doc)}: {Path(pdf_paths[i]).name} + {Path(pdf_paths[i+1]).name}")
            else:
                # 奇数个PDF，最后一个单独处理
                page_height = rect1.height  # 只占据上半部分（上半为原始高度，下半留白）
                
                # 创建新页面，高度为两个PDF高度之和
                new_page = result_doc.new_page(width=page_width, height=page_height * 2)
                
                # 只在上方放置这个PDF
                target_rect1 = pymupdf.Rect(0, 0, rect1.width, rect1.height)
                new_page.show_pdf_page(target_rect1, doc1, 0)
                
                print(f"  ✓ 页面 {len(result_doc)}: {Path(pdf_paths[i]).name} (单个，占上半部分)")
            
            doc1.close()
        
        # 保存最终PDF
        result_doc.save(output_path)
        result_doc.close()
        
        return True, "合并成功"
    except Exception as e:
        return False, f"合并失败: {str(e)}"


def merge_all_pdfs(pdf_dir=PDF_DIR, output_filename='merged.pdf'):
    output_dir = os.path.join(pdf_dir, 'merged')
    
    if not os.path.exists(pdf_dir):
        return {
            'success': False,
            'output_path': None,
            'pdf_count': 0,
            'page_count': 0,
            'message': f"目录 {pdf_dir} 不存在",
        }
    
    # 创建输出目录
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    pdf_files = sorted([str(p) for p in Path(pdf_dir).glob('*.pdf')])
    
    if not pdf_files:
        return {
            'success': False,
            'output_path': None,
            'pdf_count': 0,
            'page_count': 0,
            'message': "没有找到 PDF 文件",
        }
    
    print(f"找到 {len(pdf_files)} 个 PDF 文件")
    print("=" * 60)
    
    # 直接合并所有PDF到一个文件
    output_path = os.path.join(output_dir, output_filename)
    
    is_valid, reason = merge_pdfs_to_file(pdf_files, output_path)
    page_count = len(pdf_files) // 2
    if len(pdf_files) % 2 == 1:
        page_count += 1
    
    if is_valid:
        print("\n" + "=" * 60)
        print(f"✓ 完成: {len(pdf_files)} 个 PDF 已合并为 {output_filename}")
        print(f"  输出页数: {page_count} 页")

    return {
        'success': is_valid,
        'output_path': output_path if is_valid else None,
        'pdf_count': len(pdf_files),
        'page_count': page_count if is_valid else 0,
        'message': "合并成功" if is_valid else reason,
    }


def main():
    result = merge_all_pdfs()
    if not result['success']:
        print(f"\n✗ {result['message']}")


if __name__ == '__main__':
    main()
