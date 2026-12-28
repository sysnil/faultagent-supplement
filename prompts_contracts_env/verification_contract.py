"""Contract checks from deployed API baseline. No request/identity autofill."""
import json,urllib.parse
def validate(requests,principal):
 for r in requests:
  u=urllib.parse.urlsplit(r['path']);q=urllib.parse.parse_qs(u.query);m=r['method'];b=r.get('body')
  if u.path=='/api/cart':
   if m in ['GET','HEAD']:
    if q.get('sessionId')!=[principal]or'userId'in q:raise ValueError('CART_READ_REQUIRES_SESSION_ID_OF_TEST_PRINCIPAL')
    if q.get('currencyCode')!=['USD']:raise ValueError('CART_CURRENCY_CODE_REQUIRED')
   elif m=='POST':
    if not isinstance(b,dict)or set(b)!={'userId','item'}or b['userId']!=principal:raise ValueError('CART_ADD_EXACT_BODY_AND_IDENTITY')
    item=b['item']
    if not isinstance(item,dict)or set(item)!={'productId','quantity'}or not isinstance(item['productId'],str)or type(item['quantity'])is not int or not 1<=item['quantity']<=3:raise ValueError('CART_ITEM_CONTRACT')
   elif m=='DELETE':
    if not isinstance(b,dict)or b!={'userId':principal}:raise ValueError('CART_DELETE_EXACT_IDENTITY')
   else:raise ValueError('CART_METHOD_NOT_IN_DEPLOYED_CONTRACT')
  elif u.path=='/api/checkout':
   if m!='POST'or not isinstance(b,dict)or set(b)!={'userId','userCurrency','address','email','creditCard'}or b['userId']!=principal or b['userCurrency']!='USD':raise ValueError('CHECKOUT_DEPLOYED_BODY_CONTRACT')
   if not isinstance(b['address'],dict)or set(b['address'])!={'streetAddress','city','state','country','zipCode'}:raise ValueError('CHECKOUT_ADDRESS_CONTRACT')
   if not isinstance(b['creditCard'],dict)or set(b['creditCard'])!={'creditCardNumber','creditCardCvv','creditCardExpirationYear','creditCardExpirationMonth'}:raise ValueError('CHECKOUT_CARD_CONTRACT')
   raise ValueError('CHECKOUT_REQUIRES_EXPLICIT_PREPARED_CART_SEQUENCE_NOT_SUPPORTED_BY_TWO_STEP_W')
  elif u.path=='/api/recommendations':
   if m!='GET'or q.get('sessionId')!=[principal]or not q.get('productIds')or q.get('currencyCode')!=['USD']:raise ValueError('RECOMMENDATIONS_QUERY_CONTRACT')
 return True
def verify_response(r,principal):
 u=urllib.parse.urlsplit(r['path']);m=r['method']
 if r.get('status')!=200:return dict(value='FALSE',reason='BASELINE_HTTP_NOT_200')
 if u.path=='/api/cart'and m=='GET':
  try:x=json.loads(r['body'])
  except Exception:return dict(value='UNKNOWN',reason='CART_JSON_UNAVAILABLE')
  # Empty cart userId may legitimately be empty; acknowledged state is checked by independent monitor.
  if not isinstance(x,dict)or x.get('userId')not in ['',principal]or not isinstance(x.get('items'),list):return dict(value='FALSE',reason='WRONG_CART_PRINCIPAL_OR_SCHEMA')
 return dict(value='TRUE',reason='OWNED_REQUEST_CONTRACT_AND_RESPONSE_SCHEMA',business_correctness_beyond_schema='UNKNOWN')
def public_contract():
 return dict(source='Normal deployed API baseline plus frozen source/provenance in protocol/API_CONTRACT_PROVENANCE.json',cart_read=dict(method='GET',path='/api/cart',query={'sessionId':'EXACT provided principal','currencyCode':'USD'},wrong_query='userId is NOT a cart-read query parameter'),cart_add=dict(method='POST',path='/api/cart',body={'userId':'EXACT principal','item':{'productId':'observed product ID','quantity':'integer 1..3'}}),cart_delete=dict(method='DELETE',path='/api/cart',body={'userId':'EXACT principal'}),recommendations=dict(method='GET',path='/api/recommendations',query={'productIds':'observed product ID','sessionId':'EXACT principal','currencyCode':'USD'}),browse=dict(method='GET',path='/'),ads=dict(method='GET',path='/api/data?contextKeys=books',source='deployed independent normal business route baseline'),product_list=dict(method='GET',path='/api/products'),product_detail=dict(method='GET',path='/api/products/{observed id}'),checkout='Preserved as legal. Mutating checkout needs a prepared cart sequence beyond current 1..2-step W; do not improvise or claim supported causal exposure.')
