import os
import re
from pathlib import Path

try:
    from PyPDF2 import PdfReader
except ImportError:
    print("需要安装 PyPDF2: pip install PyPDF2")
    exit(1)


PDF_DIR = 'pdf_attachments'

def is_standard_invoice(pdf_path):
    """
    检查 PDF 是否是标准发票
    标准发票需要包含以下关键信息：
    1. "发票" 关键字
    2. 发票号码 (数字)
    3. 开票日期
    4. 金额/合计
    """
    try:
        reader = PdfReader(pdf_path)
        text = ""
        
        # 提取所有页面的文本
        for page in reader.pages:
            text += page.extract_text() + "\n"
        
        # 转换为小写以便查找
        text_lower = text.lower()
        
        # 检查关键字
        required_keywords = [
            r'发票',  # 必须有"发票"字样
            r'[\d]{8,}',  # 发票号码（至少8位数字）
        ]
        
        # 金额关键字（至少有一个）
        amount_keywords = [
            r'合计',
            r'金额',
            r'小计', 
            r'￥',
            r'¥',
            r'合\s*计'
        ]
        
        # 发票要素（至少有一个）
        invoice_elements = [
            r'纳税人识别号',
            r'税号',
            r'统一社会信用代码',
            r'开票人',
            r'复核人',
            r'收款人'
        ]
        
        # 检查是否包含所有必需的关键字
        for keyword in required_keywords:
            if not re.search(keyword, text):
                return False, f"缺少关键信息: {keyword}"
        
        # 检查是否包含金额信息
        has_amount = any(re.search(keyword, text_lower) for keyword in amount_keywords)
        if not has_amount:
            return False, "缺少金额信息"
        
        # 检查是否包含发票要素
        has_element = any(re.search(keyword, text) for keyword in invoice_elements)
        if not has_element:
            return False, "缺少发票必要要素"
        
        return True, "是标准发票"
        
    except Exception as e:
        return False, f"无法读取PDF: {str(e)}"


def validate_invoices(pdf_dir=PDF_DIR):
    unuseful_dir = os.path.join(pdf_dir, 'unuseful')
    
    if not os.path.exists(pdf_dir):
        return {
            'valid_count': 0,
            'invalid_count': 0,
            'valid_files': [],
            'moved_files': [],
            'errors': [f"目录 {pdf_dir} 不存在"],
        }
    
    # 创建 unuseful 文件夹
    if not os.path.exists(unuseful_dir):
        os.makedirs(unuseful_dir)
    
    pdf_files = list(Path(pdf_dir).glob('*.pdf'))
    
    if not pdf_files:
        return {
            'valid_count': 0,
            'invalid_count': 0,
            'valid_files': [],
            'moved_files': [],
            'errors': ["没有找到 PDF 文件"],
        }
    
    print(f"找到 {len(pdf_files)} 个 PDF 文件")
    print("=" * 60)
    
    valid_count = 0
    invalid_count = 0
    valid_files = []
    moved_files = []
    errors = []
    
    for pdf_file in pdf_files:
        is_valid, reason = is_standard_invoice(str(pdf_file))
        
        if is_valid:
            print(f"✓ {pdf_file.name} - 有效发票")
            valid_count += 1
            valid_files.append(str(pdf_file))
        else:
            print(f"✗ {pdf_file.name} - 无效 ({reason})")
            # 移动无效的发票到 unuseful 文件夹
            try:
                import shutil
                target_path = os.path.join(unuseful_dir, pdf_file.name)
                shutil.move(str(pdf_file), target_path)
                print(f"  已移动到 unuseful 文件夹")
                invalid_count += 1
                moved_files.append(target_path)
            except Exception as e:
                print(f"  移动失败: {str(e)}")
                errors.append(f"移动失败 {pdf_file.name}: {str(e)}")
    
    print("=" * 60)
    print(f"统计: 有效发票 {valid_count} 个, 已删除 {invalid_count} 个")

    return {
        'valid_count': valid_count,
        'invalid_count': invalid_count,
        'valid_files': valid_files,
        'moved_files': moved_files,
        'errors': errors,
    }


def main():
    result = validate_invoices()
    if result['errors']:
        print("存在错误:")
        for error in result['errors']:
            print(error)


if __name__ == '__main__':
    main()
