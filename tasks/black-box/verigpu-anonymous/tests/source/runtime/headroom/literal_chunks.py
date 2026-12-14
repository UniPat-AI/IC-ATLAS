"""Linear lexical serialization of sized binary/octal/hex literals as exact concatenations."""
import hashlib
DIGITS={'b':set('01xXzZ?_'),'o':set('01234567xXzZ?_'),'h':set('0123456789abcdefABCDEFxXzZ?_')}
BITS={'b':1,'o':3,'h':4}
def split_token(width,signed,base,data,chunk_bits):
 digits=data.replace('_','').lower();bpd=BITS[base];parts=[]
 for digit in digits:
  if digit in 'xz?':parts.append(('z'if digit=='?'else digit)*bpd)
  else:parts.append(format(int(digit,16 if base=='h'else 8 if base=='o'else 2),'0%db'%bpd))
 bits=''.join(parts)
 if len(bits)<width:bits=(bits[0]if bits[0]in'xz'else'0')*(width-len(bits))+bits
 bits=bits[-width:]
 chunks=[bits[i:i+chunk_bits]for i in range(0,len(bits),chunk_bits)]
 expression='{'+', '.join(str(len(c))+"'b"+c for c in chunks)+'}'
 if signed:expression='$signed('+expression+')'
 assert ''.join(chunks)==bits and len(bits)==width
 return expression,{'width':width,'signed':signed,'base':base,'chunks':len(chunks),'bits_sha256':hashlib.sha256(bits.encode()).hexdigest()}

def rewrite(text,*,max_digit_chars=4096,chunk_bits=2048):
 """Skip comments, strings and escaped identifiers; rewrite only complete sized literal tokens."""
 assert max_digit_chars>=0 and chunk_bits>0
 out=[];records=[];i=0;copy_from=0;size=len(text)
 while i<size:
  if text.startswith('//',i):
   j=text.find('\n',i+2);i=size if j<0 else j+1;continue
  if text.startswith('/*',i):
   j=text.find('*/',i+2)
   if j<0:raise ValueError('unterminated trusted generated comment')
   i=j+2;continue
  if text[i]=='"':
   i+=1
   while i<size:
    if text[i]=='\\':i+=2
    elif text[i]=='"':i+=1;break
    else:i+=1
   else:raise ValueError('unterminated trusted generated string')
   continue
  if text[i]=='\\':
   i+=1
   while i<size and not text[i].isspace():i+=1
   continue
  if '0'<=text[i]<='9' and(i==0 or not(text[i-1].isalnum()or text[i-1]in'_$')):
   j=i+1
   while j<size and(text[j]in'0123456789_'):j+=1
   if j<size and text[j]=="'":
    k=j+1;signed=k<size and text[k]in'sS'
    if signed:k+=1
    if k<size and text[k].lower()in DIGITS:
     base=text[k].lower();start=k+1;end=start
     while end<size and text[end]in DIGITS[base]:end+=1
     if end>start and end-start>max_digit_chars:
      width=int(text[i:j].replace('_',''))
      if width<1:raise ValueError('nonpositive sized literal width')
      replacement,record=split_token(width,signed,base,text[start:end],chunk_bits)
      record.update(offset=i,original_bytes=end-i,replacement_bytes=len(replacement))
      out.extend((text[copy_from:i],replacement));records.append(record);copy_from=end;i=end;continue
     if end>start:i=end;continue
   i=j;continue
  i+=1
 out.append(text[copy_from:]);return ''.join(out),records
