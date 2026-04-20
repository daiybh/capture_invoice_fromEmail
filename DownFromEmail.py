import imaplib
import email
from email.header import decode_header
import os
import dotenv
dotenv.load_dotenv()

def decode_mime_text(encoded_value):
    """稳健解码 MIME 头部，兼容常见中文编码和错误声明。"""
    if not encoded_value:
        return ''

    decoded_text = ''
    for part, encoding in decode_header(encoded_value):
        if isinstance(part, bytes):
            candidates = []
            if encoding:
                candidates.append(encoding)
            candidates.extend(['utf-8', 'gb18030', 'gbk', 'latin1'])

            for candidate in candidates:
                try:
                    decoded_text += part.decode(candidate)
                    break
                except (LookupError, UnicodeDecodeError):
                    continue
            else:
                decoded_text += part.decode('utf-8', errors='replace')
        else:
            decoded_text += part

    return decoded_text

def decode_filename(encoded_name):
    """解码邮件附件文件名"""
    return decode_mime_text(encoded_name)


# 创建下载目录
download_dir = 'pdf_attachments'
if not os.path.exists(download_dir):
    os.makedirs(download_dir)


IMAP_SERVER = os.getenv('IMAP_SERVER', 'YOUR_IMAP_SERVER')

IMAP_USER = os.getenv('IMAP_USER', 'YOUR_EMAIL')
IMAP_PASSWORD = os.getenv('IMAP_PASSWORD', 'YOUR_PASSWORD')
IMAP_FOLDER = os.getenv('IMAP_FOLDER', 'YOUR_FOLDER')
print(f"连接 IMAP 服务器: {IMAP_SERVER}")
mail = imaplib.IMAP4_SSL(IMAP_SERVER)
print(f"已登录: {IMAP_USER}")
mail.login(IMAP_USER, IMAP_PASSWORD)
print(f"已选择文件夹: {IMAP_FOLDER}")
status, mailbox_data = mail.select(IMAP_FOLDER)
if status != 'OK':
    print(f"选择文件夹失败: {IMAP_FOLDER} 状态: {status}")
    print("可用的邮箱文件夹:")
    status, mailboxes = mail.list()
    for mailbox in mailboxes:
        print(f"  {mailbox}")
    raise Exception(f"请在 .env 中设置正确的 IMAP_FOLDER。示例：'INBOX' 或 '[Gmail]/All Mail'")


# 搜索所有邮件
status, messages = mail.search(None, 'ALL')
email_ids = messages[0].split()
print(f"找到 {len(email_ids)} 封邮件")
iPos=0
def process_email(iPos,email_id):
    status, msg_data = mail.fetch(email_id, '(RFC822)')
    print(f"{iPos} 正在处理邮件: {email_id}")
    print(f"{iPos} {status} ")

    for response_part in msg_data:
        if isinstance(response_part, tuple):
            msg = email.message_from_bytes(response_part[1])
            subject = decode_mime_text(msg['Subject'])
            print(f"{iPos} 主题: {subject}")
            print(f"{iPos} 发件人: {msg['From']}")
            print(f"{iPos} 收件人: {msg['To']}")
            print(f"{iPos} 日期: {msg['Date']}")
            print(f"{iPos} Message-ID: {msg['Message-ID']}")
            # 下载 PDF 附件
            iCount=0
            for part in msg.walk():
                if part.get_content_maintype() == 'application':
                    # 检查是否是 PDF 文件
                    content_type = part.get_content_type().lower()
                    orgfilename = part.get_filename()
                    filename = decode_filename(orgfilename)
                    #print(f"type:{content_type} 附件: {orgfilename} 解码后: {filename}")

                    
                    # PDF 可能是 application/pdf 或 application/octet-stream
                    is_pdf = 'pdf' in content_type or (filename and filename.lower().endswith('.pdf'))
                    #print(f"is_pdf: {is_pdf}")
                    if is_pdf and filename:
                        decoded_filename = filename
                        
                        # 保存PDF文件
                        filepath = os.path.join(download_dir,f"{iPos}_{iCount}_{decoded_filename}")
                        with open(filepath, 'wb') as f:
                            f.write(part.get_payload(decode=True))
                        print(f"{iPos}  已下载: {decoded_filename}")
                        iCount += 1            
            print("---")


for i in email_ids:
    print(f"正在处理: {i}")
    try:
        process_email(iPos, i)
    except Exception as e:
        print(f"处理邮件 {i} 时出错: {e}")  
    iPos += 1

mail.close()
mail.logout()