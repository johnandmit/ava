f = open('src/ui/static/index.html', encoding='utf-8')
content = f.read()
f.close()

# Fix 2: find exact context around send({action:'get_state'}); before break
idx = content.find("send({action:'get_state'});")
# show surrounding 200 chars
print("=== FIX 2 CONTEXT ===")
print(repr(content[idx-200:idx+100]))
print()

# Fix 4: find exact appendMsg innerHTML area
idx4 = content.find('div.innerHTML = `')
print("=== FIX 4 CONTEXT ===")
print(repr(content[idx4:idx4+300]))
