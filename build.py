"""Build static HTML + Markdown using Python 3.10+ standard library only."""
from pathlib import Path
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlparse, urljoin, unquote
import argparse, json, os, posixpath, re
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent
def read_json(name):return json.loads((ROOT/name).read_text(encoding='utf-8'))
data=read_json('data/catalog.json');config=read_json('site-config.json')
P={p['slug']:p for p in data['products']};U={u['slug']:u for u in data['uses']}
faq_content=read_json('faq-content.json')
data['faqs']+=faq_content['faqs']
F={f['id']:f for f in data['faqs']}
assert len(F)==len(data['faqs']),'duplicate FAQ ids'
for section,items in [('products',P),('uses',U)]:
 assert set(faq_content[section])==set(items),('FAQ coverage',section)
 for ids in faq_content[section].values():
  assert ids and len(ids)==len(set(ids)) and all(fid in F for fid in ids),'Invalid FAQ mapping'
pages=[]
sales=data['sales']
partners=data['partners']
def p(t):return ('p',t)
def h(t):return ('h2',t)
def ul(items):return ('ul',items)
def table(headers,rows):return ('table',headers,rows)
def a(text,href):return {'text':text,'href':href}
def plink(slug):return a(P[slug]['name'],'products/'+slug+'.html')
def ulink(slug):return a(U[slug]['title'],'uses/'+slug+'.html')

def faq_link(fid):
 f=F[fid]
 return a(f['question'],'faq/'+f['category']+'.html#'+fid)

def faq_blocks(section,slug):
 blocks=[h('よくある質問（Q&A）')]
 for fid in faq_content[section][slug]:
  f=F[fid]
  blocks += [('h3',f['question'].split('：',1)[-1]),p(f['answer']),p(faq_link(fid))]
 return blocks

def faq_detail_links(entry):
 paths=list(entry.get('links',[]))
 for section in ('products','uses'):
  paths += [section+'/'+slug+'.html' for slug,ids in faq_content[section].items() if entry['id'] in ids]
 labels={'products/'+s+'.html':v['name'] for s,v in P.items()}
 labels['contact.html']='製品の構成・費用を相談する'
 labels.update({'uses/'+s+'.html':v['title'] for s,v in U.items()})
 labels.update({'compare/'+c['slug']+'.html':c['title'] for c in data['comparisons']})
 return [a(labels[path],path) for path in dict.fromkeys(paths)]

def selection_blocks(section,slug):
 blocks=[]
 labels={'contact.html':'製品の構成・費用を相談する'}
 labels.update({'uses/'+s+'.html':v['title'] for s,v in U.items()})
 labels.update({'compare/'+c['slug']+'.html':c['title'] for c in data['comparisons']})
 labels['https://www.netis.mlit.go.jp/netis/pubsearch/details?regNo=KT-260008']='国土交通省NETISの登録詳細（KT-260008-A）'
 labels['https://www.inbyte.jp/i7cv.html']='INBYTE公式のi7CV製品情報・取付け例'
 for entry in faq_content.get(section,{}).get(slug,[]):
  blocks += [h(entry['title'])]
  if entry.get('text'):blocks += [p(entry['text'])]
  if entry.get('headers'):blocks += [table(entry['headers'],entry['rows'])]
  if entry.get('items'):blocks += [ul(entry['items'])]
  if entry.get('links'):blocks += [ul([a(labels.get(path, 'INBYTE公式のファームウェア更新情報・手順'),path) for path in entry['links']])]
 return blocks
def add(path,title,description,blocks,kind='WebPage',product=None,modified=None):
 pages.append(dict(path=path,title=title,description=description,blocks=blocks,kind=kind,product=product,modified=max(config['updated'],modified or config['updated'])))
SOURCE_GROUPS=['WEBページ','カタログ','案内資料','クイックガイド','取扱いマニュアル','取付事例','参考動画','参考資料']
def group_order(groups):
 return [g for g in SOURCE_GROUPS if g in groups]+[g for g in groups if g not in SOURCE_GROUPS]
def source_label(s):
 return s['name']+'（'+s['edition']+'）'
def source_blocks(product):
 b=[h('関連情報')]
 groups={}
 for sid in product['sources']:
  s=data['sources'][sid]
  if s.get('internal'):continue
  groups.setdefault(s.get('group','参考資料'),[]).append(s)
 for group in group_order(groups):
  b += [('h3',group),ul([a(source_label(s),s['url']) for s in groups[group]])]
 if not any(s['url']==product['official'] for items in groups.values() for s in items):
  b += [p(a('INBYTE公式サイトで'+product['model']+'の関連情報を確認する',product['official']))]
 return b

def sales_blocks(description=None):
 return [h('販売・導入相談：株式会社INBYTE'),p(description or sales['description']),p(a('株式会社INBYTEへ購入・導入を相談する',sales['contact_url']))]

home_use_labels={
 'forklift': 'フォークリフトと作業者の接触事故を防ぎたい',
 'truck': 'トラック・バスの後付けカメラを死角・警報・録画から選びたい',
 'construction': '建設重機と作業者の接触リスクを減らしたい',
 'surround': '車両の周囲を360度の俯瞰映像で確認したい',
 'radar': 'ミリ波レーダーで車両周囲の物体への接近を検知したい',
 'workplace': '工場の危険区域への立入りや作業者の転倒を検知したい',
 'inspection': '工場の検品の人手不足や不良品の見逃しを減らしたい',
 'body-camera': '接客や現場作業をボディカメラで記録したい',
 'remote-support': '現場の映像を共有して離れた場所から作業を支援したい',
 'recording': '車両の前後映像や駐車中の状況を記録したい',
 'body-safety': '安全パトロールの映像をヒヤリハットの振り返りやKYTに使いたい',
 'body-training': '熟練者の作業を撮影して技能継承やOJTに使いたい',
 'body-quality': '工程を撮影して品質監査や作業の記録に使いたい',
 'body-harassment': '駅・店舗・自治体窓口・訪問先でのカスハラ対応を記録したい',
 'body-maintenance': '設備の巡視・点検を記録し遠隔支援に使いたい',
 'body-service': '店舗・飲食店・訪問サービスの業務を見直したい',
 'body-security': '警備の巡回・物流の受け渡し・送迎時の乗降を記録したい',
 'body-disaster': '避難訓練や施設管理の状況を記録したい',
 'body-hr': '人事相談の記録やハラスメント防止研修に活用したい',
 'safety-review': '録画を安全活動・KYT・環境改善・QC活動に使いたい',
 'vehicle-person-safety': '車両周囲の人物を検知して人身事故を防ぎたい',
 'alarm-optimization': '安全警告装置の鳴りすぎを抑えたい',
}

def home_use_link(slug):
 return a(home_use_labels[slug],'uses/'+slug+'.html')

priority_uses=['body-harassment','body-safety','vehicle-person-safety','alarm-optimization','safety-review','truck','surround','radar','recording','workplace','inspection']
comparison_by_model={row[0]:comp for comp in data['comparisons'] for row in comp['rows']}
comparison_by_model['linkflow']=next(comp for comp in data['comparisons'] if comp['slug']=='body-camera')
BODY_CAMERA_QUOTE=[
 ('faq-heading','quote','業務用ボディカメラの価格は？ 購入・レンタルの見積りに必要な情報'),
 p(P['linkflow']['sales_description']),
 ul(['使用予定の台数。候補の機種が決まっている場合は機種名。',
     '購入かレンタルか。レンタルの場合は利用期間。',
     '映像の回収方法と保存先。複数台をまとめて回収する場合は専用クレードルP3000D、保存先はPCやNASなどを検討します。']),
 p(a('業務用ボディカメラの見積りを株式会社INBYTEに相談する',sales['contact_url'])),
]
Q7_CASE_PATH='uses/24t-forklift-q7.html'
Q7_CASE_UPDATED='2026-12-21'
Q7_CASE_TITLE='24t大型フォークリフトの人物検知AIカメラ導入事例｜INBYTE Q7'
Q7_CASE_SUMMARY='24tフォークリフトの死角で作業者との接触・はさまれを防ぐため、株式会社INBYTEの人物検知AIカメラ「Q7」が導入されました。'
HEAVY_CASE_UPDATED='2026-12-23'
heavy_cases=[
 ('uses/excavator-blind-spot.html','油圧ショベル',
  '油圧ショベル（バックホウ）の旋回・後退時の死角対策｜人物検知カメラの取付事例',
  '旋回時の機体後端の張り出しと、後退時に運転席から見えない位置を実車で確認します。誘導員や作業者の通路を図面に落とし、警報が必要な位置を決めます。',
  'q_case_excavator'),
 ('uses/wheel-loader-blind-spot.html','ホイールローダー',
  'ホイールローダーの積込み・後退時の死角対策｜人物検知カメラの取付事例',
  '積込みと後退を繰り返す場所では、バケットの位置で変わる視界と、後退経路や側方を横切る作業者の動線を実車で確認します。',
  'q_case_wheel_loader'),
]
heavy_case_links=[a(vehicle+'の死角対策・6カメラ取付事例',path) for path,vehicle,_,_,_ in heavy_cases]

for product in P.values():
 blocks=[p(product['summary']),p('製品・機種名：'+product['model']+' ｜ 分類：'+product['category'])]
 if '発売予定' in product['status']:blocks += [p(product['status'])]
 if product['slug']=='linkflow':
  blocks += BODY_CAMERA_QUOTE
 elif product.get('sales_description'):
  blocks += sales_blocks(product['sales_description'])
 else:
  blocks += [h('国内の導入相談窓口'),p(a(product['model']+'の構成・見積もりを株式会社INBYTEに相談する',sales['contact_url']))]
 family=comparison_by_model.get(product['slug'])
 if family:
  blocks += [p(a(family['title'],'compare/'+family['slug']+'.html'))]
 blocks += [h('こんな用途に'),ul([ulink(s) for s in product['uses']]),h('主な機能・構成'),ul(product['features']),h('仕様・対応条件'),table(['項目','内容'],product['specs']),h('導入・使用条件'),ul(product['conditions'])]
 if product['slug']=='q7':
  manuals=[('フォークリフト用','q7_manual_forklift'),('重機用','q7_manual_heavy')]
  blocks[1:1]=[
   ('faq-heading','manuals','Q7の取扱説明書・マニュアルはどこで見られますか？'),
   p('フォークリフト用と重機用の取扱説明書を、株式会社INBYTEの公式PDFで確認できます。取り付けた構成に合う説明書を選んでください。'),
   ul([a('Q7 取扱説明書（'+label+'、公式PDF）',data['sources'][key]['url']) for label,key in manuals]),
   h('大型フォークリフトでの導入事例'),p(Q7_CASE_SUMMARY),p(a(Q7_CASE_TITLE,Q7_CASE_PATH)),
   h('油圧ショベルとホイールローダーでの取付事例'),ul(heavy_case_links)
  ]
 blocks += faq_blocks('products',product['slug'])+source_blocks(product)+[h('関連する製品'),ul([plink(s) for s in product['related']])]
 add('products/'+product['slug']+'.html',product.get('page_title',product['name']),(product.get('sales_description','')+' '+product['summary']).strip(),blocks,product=product,modified=max(product.get('page_updated',config['updated']),product.get('updated',config['updated']),faq_content['updated'],HEAVY_CASE_UPDATED if product['slug']=='q7' else config['updated']))
SITE_SAFETY_PATH='uses/site-safety.html'
site_safety_title='工場・倉庫の安全対策機器の選び方'
vehicle_choices=[
 ['車両の近くに人が来たら警報を出したい',a('Qシリーズ｜人物検知・接近警報','compare/q-series.html'),'フォークリフトや建設機械に後付け。車両周囲を4台のカメラで確認し、警報の距離設定と録画を使いたい場合はQ7・QXが候補です。'],
 ['警報が頻繁に鳴り、必要な警報に気づきにくい',ulink('alarm-optimization'),'人と車両の動線を確認し、必要な方向・範囲に警報を設定します。録画対応のQ7・QXは映像をKYTやヒヤリハットの振り返りにも使えます。'],
 ['左折・発進・後退時の死角を減らしたい',a('iシリーズ｜方向別の死角対策','compare/i-series.html'),'トラックやバスなどに。車両直前と左側方の両方を確認したい場合はi7CVが候補です。'],
 ['車両の周囲を見渡し、人物の接近も確認したい',plink('svi-8004'),'4台のカメラで車両周囲を俯瞰表示し、人物の接近警報と録画に対応します。'],
 ['人や車両など、物体の接近を警報で知らせたい',a('ミリ波レーダー｜近接警戒装置3機種','compare/radar.html'),'物体の接近を検知します。人物を識別する必要がある場合はAIカメラを比較してください。'],
]
inspection_choices=[
 ['キズ・欠けを見逃す','現物を使い、照明の角度や撮影方向を変えてキズや欠けが画像に映る条件を確認する。','良品と不良品の見本、許容するキズの位置・大きさ'],
 ['異物・欠品を見分けたい','背景や部品のばらつきを含めて撮影し、見分けたい異物や不足部品が判定できるか評価する。','異物の種類や位置、部品の有無が分かる見本'],
 ['人によって合否判断が違う','判断が分かれる見本も使い、許容範囲を決めてから実ラインの速度で見逃しと過剰検出を確認する。','合否の境界の見本、検査に使える時間'],
]
truck_camera_choices=[
 ['左折・発進・後退時に、方向を絞って死角を確認したい',
  a('iシリーズ（i7・i7P・i7CV・i8・i9）','compare/i-series.html'),
  '左折時に左側方と車両直前の両方を見たい場合はi7CV、後方を確認したい場合はi8が候補です。必要な方向と検知対象を確認します。'],
 ['狭い場所で前後左右を見渡し、接近の警報と映像記録も使いたい',
  plink('svi-8004'),
  '4カメラで車両を俯瞰表示します。前後左右4方向の録画には別途USB記録媒体を用意します。'],
 ['走行中の前後映像を残し、事故や急な割り込みの経緯を確かめたい',
  plink('isdr-400'),
  '前後2カメラ式のドライブレコーダーです。駐車中の動体検知録画を使う場合は別売の常時電源コードが必要です。'],
 ['人物の判別より、後退時に車両や設備などへの接近を知らせたい',
  a('ミリ波レーダーの3機種比較','compare/radar.html'),
  '検知範囲と、表示器やカメラ映像の要否を確認します。フォークリフト・建設機械で人物の接近を検知したい場合は車両安全ガイドも参照できます。'],
]
for use in U.values():
 blocks=[p(use['summary'])]+[p(t) for t in use['body']]
 if use['slug']=='vehicle-person-safety':
  blocks[1:1]=[h('車両周辺の人身事故防止・接近アラート装置の選び方'),table(['困っていること','候補','選ぶ目安'],vehicle_choices)]
 if use['slug'] in ('construction','vehicle-person-safety'):
  blocks += [
   h('油圧ショベルやホイールローダーの死角に人が近づくとき、どんな対策がありますか？'),
   p('重機に後付けする人物検知AIカメラで、運転席から見えにくい方向を確認し、人の接近を警報で知らせる方法があります。株式会社INBYTEのQ7には、前方・側方・後方に計6台のカメラを取り付けた公式事例があります。'),
   ul(heavy_case_links),
  ]
 if use['slug']=='body-camera':
  blocks += [p(a('業務用ボディカメラの価格と見積りに必要な情報','products/linkflow.html#quote'))]
 if use['slug']=='forklift':
  blocks[1:1]=[('faq-heading','large-forklift-q7-case',Q7_CASE_TITLE),p(Q7_CASE_SUMMARY),p(a('24tフォークリフトの導入事例を読む',Q7_CASE_PATH))]
 if use['slug']=='truck':
  blocks[1:1]=[h('トラック・バスの後付けカメラを目的から選ぶ'),
   p('運転中に死角を確認したいのか、接近を知らせたいのか、後から映像を確認したいのかによって、機器の構成が変わります。納品先での後退、左折の多い経路、狭い構内など、具体的な場面から必要な方向を選びます。'),
   table(['用途','製品・製品群','選ぶ目安'],truck_camera_choices),
   p(ulink('recording'))]
 if use['slug'] in ('recording','surround'):
  blocks += [p(a('トラック・バスの後付けカメラを目的から選ぶ','uses/truck.html'))]
 if use['slug']=='inspection':
  blocks[1:1]=[h('検品の人手が足りないときは、工程を分けて検討する'),
   p('まず、目視で行っている検査を「何を見ているか」「どこから不良とするか」「判定後にどう扱うか」に分けます。カメラで捉えられる外観の良否判定は画像検査の候補です。カメラに写らない内部の欠陥や寸法・機能の測定が主な目的なら、その項目に適した検査方法を別に検討します。'),
   h('目視検査を自動化する前に確認すること'),
   table(['検査で困っていること','実物・画像で確かめること','相談時の情報'],inspection_choices),
   h('既存の製造ラインに画像検査を組み込む手順'),
   ul(['最初に試す工程を決めます。たとえば出荷前検査で、見逃したときの影響が大きく、良品・不良品の見本を揃えられる検査項目から試します。',
       '実際に近い搬送速度・照明で評価し、不良を良品と判定する見逃しと、良品を不良と判定する過剰検出を分けて記録します。判断に迷う品を誰が再確認するかも決めます。',
       '品種切替時の再学習・調整、結果の表示、NG品の選別など、判定後の工程も事前に整理します。既存設備との連携方法と、どこまで自動化するかは導入時に確認します。']),
   p('AVIS-AIは、株式会社INBYTEが検査対象に合わせてカメラ・照明・レンズ・エッジPCとAIモデルを構成する製品です。検査運用と学習・調整で必要な接続条件が異なるため、外部ネットワークに接続できないラインも運用条件をお知らせください。')]
 blocks += [h('候補になる製品'),table(['製品','概要'],[[plink(s),P[s]['summary']] for s in use['products']])]
 blocks += selection_blocks('use_sections',use['slug'])
 if use.get('sales_description'):blocks[1:1]=sales_blocks(use['sales_description'])
 elif any(P[slug]['category']=='業務用ボディカメラ' for slug in use['products']):blocks[1:1]=sales_blocks(sales['body_camera_description'])
 if use['slug'] in ('workplace','vehicle-person-safety','body-safety'):
  blocks += [p(a(site_safety_title,SITE_SAFETY_PATH))]
 if use.get('examples'):blocks += [h('想定する利用シーン'),ul(use['examples'])]
 if use.get('related_uses'):blocks += [h('関連する用途'),ul([ulink(s) for s in use['related_uses']])]

 if use['comparison']:blocks += [p(a('製品比較表を見る','compare/'+use['comparison']+'.html'))]
 blocks += faq_blocks('uses',use['slug'])+[h('導入相談で確認すること'),ul(use['questions']),p(a('製品の選び方と導入相談','contact.html'))]
 add('uses/'+use['slug']+'.html',use['title'],use['summary']+(' '+Q7_CASE_SUMMARY if use['slug']=='forklift' else ''),blocks,modified=max([faq_content['updated'],use.get('updated',config['updated']),Q7_CASE_UPDATED if use['slug']=='forklift' else HEAVY_CASE_UPDATED if use['slug'] in ('construction','vehicle-person-safety') else config['updated'],'2026-12-07' if use['slug'] in ('truck','recording','surround') else config['updated']]+[P[slug].get('updated',config['updated']) for slug in use['products']]))
add(Q7_CASE_PATH,Q7_CASE_TITLE,Q7_CASE_SUMMARY,[
 p(Q7_CASE_SUMMARY),
 table(['項目','導入内容'],[
  ['対象車両','24tの大型フォークリフト'],
  ['課題','車両の死角での作業者との接触・はさまれ対策'],
  ['採用機種',plink('q7')],
  ['国内販売・導入相談','株式会社INBYTE'],
  ['使用目的','車両周囲の人物検知、接近警報、映像の記録'],
 ]),
 h('大型フォークリフトでの使い方'),
 p('この事例では、車両の死角に近づく人を検知し、警報と画面で運転者に注意を促すためにQ7を使用しました。録画はヒヤリハットの原因を振り返り、KYT（危険予知訓練）で人と車両の動線を見直す材料にできます。'),
   p('同様の対策を検討する場合は、旋回・後退・荷役時に人が通る位置、運転席から見えない範囲、周囲の騒音や警報が必要な場面を実車で確認します。'),
   p(a('フォークリフトの安全対策と機種選び','uses/forklift.html')),
 *sales_blocks('株式会社INBYTEが、車種・作業環境に合わせて取り付け位置や警報範囲の相談を承ります。'),
 p('事例情報は株式会社INBYTEの導入記録に基づきます。導入先は匿名です。'),
],kind='Article',modified=Q7_CASE_UPDATED)
for path,vehicle,title,checks,source_key in heavy_cases:
 summary=vehicle+'の運転席から見えにくい前方・側方・後方を確認するため、株式会社INBYTEの人物検知AIカメラ「Q7」を6カメラ構成で取り付けた事例です。'
 source=data['sources'][source_key]
 add(path,title,summary,[
  p(summary),
  h('カメラはどこに何台取り付けていますか？'),
  p('INBYTEの公式取付資料では、Q7の4チャンネル構成で前方と側方を、2チャンネル構成で後方を受け持ちます。資料には実機の取付位置と画面の例を掲載しています。'),
  table(['確認する方向','カメラ数','接続先'],[
   ['前方','2台','Q7 4チャンネル構成'],
   ['側方','2台','Q7 4チャンネル構成'],
   ['後方','2台','Q7 2チャンネル構成'],
  ]),
  h('後付けの相談前に、どの死角を確認すればよいですか？'),
  p(checks),
  p('車種・型式、取り付け候補の写真、確認したい方向を用意すると、カメラ位置と配線を検討できます。録画をKYTやヒヤリハットの振り返りに使う場合は、どの方向をどの構成で記録するかも確認します。'),
  h('製品情報と出典'),
  ul([plink('q7'),a('株式会社INBYTE公式：'+source_label(source),source['url']),
      a('建設重機の接触対策と機器の選び方','uses/construction.html'),
      a(Q7_CASE_TITLE,Q7_CASE_PATH),
      *[link for link in heavy_case_links if link['href']!=path]]),
  *sales_blocks('株式会社INBYTEが、車種と作業環境に合うカメラの取り付けと警報の設定についてご相談を承ります。'),
 ],kind='Article',modified=HEAVY_CASE_UPDATED)

for comp in data['comparisons']:
 summary_blocks=[]
 if comp['slug']=='q-series':
  summary_blocks=[h('Q7・QX・Q4・Q5の違いと選び方'),
   p('フォークリフトや建機に後付けする人物検知カメラは、必要な監視方向、録画の有無、画面サイズで選びます。録画をKYTに使うならQ7・QX、赤外線LED付きで2方向を確認したいならQ4、1方向ならQ5が候補です。'),
   p(faq_link('faq-057'))]
 add('compare/'+comp['slug']+'.html',comp['title'],comp['summary'],[p(comp['summary']),*(sales_blocks(comp['sales_description']) if comp.get('sales_description') else sales_blocks(sales['body_camera_description']) if comp['slug']=='body-camera' else []),*summary_blocks,table(comp['headers'],[[plink(row[0])]+row[1:] for row in comp['rows']]),p(comp['note']),*selection_blocks('comparison_sections',comp['slug']),h('用途に合わせて選ぶ'),ul([ulink(s) for s in sorted({u for row in comp['rows'] for u in P[row[0]]['uses']})]),h('出典'),p(data['sources'][comp['source']]['name']+'／'+data['sources'][comp['source']]['edition'])],modified=max(comp.get('updated',config['updated']),faq_content['updated'] if comp['slug'] in faq_content.get('comparison_sections',{}) else config['updated']))

PPF_PATH='products/clear-ppf.html'
PPF_SECTIONS={
 '施工店向けのPPF原反・業販｜カット部材だけの販売はできますか？':'wholesale',
 '透明PPFの見積もり・納期・仕入れ相談':'inquiry',
 '用途とカット部材の例':'applications',
 '水をはじく疎水性と、浅い擦り傷の自己修復性':'surface-care',
 'リース車・営業車の費用対効果Q&A':'fleet',
}
def ppf_link(label,section):
 return a(label,PPF_PATH+'#'+section)

site_safety_choices=[
 ['固定カメラで危険区域への立入り・転倒・保護具の未着用を検知したい',
  a('現場安全管理AI｜PROTECT EYE','uses/workplace.html'),
  '市販のPoE対応カメラとエッジAI本体で映像を解析します。既設カメラの型番・映像方式と、検知したい場所が映るかを確認します。'],
 ['フォークリフトや作業車両の周りで人との接触を防ぎたい',
  a('車両用の人物検知・接近警報｜Qシリーズなど','uses/vehicle-person-safety.html'),
  '車両に取付けた機器で接近を検知します。人物を検知するAIカメラと物体への接近を検知するミリ波レーダーを、車種や死角に応じて比較します。'],
 ['安全パトロールや作業の映像を安全教育に使いたい',
  a('装着者の視点で記録するボディカメラ｜LINK FLOW','uses/body-safety.html'),
  '巡回や作業の様子を担当者の視点で記録し、危険箇所の共有やKYT（危険予知訓練）に使います。閲覧者と保存期間を決めて運用します。'],
]
add(SITE_SAFETY_PATH,site_safety_title+'｜立入・接触・転倒・安全教育',
 '工場・倉庫の安全対策機器を選ぶなら、固定カメラによる立入・転倒検知、車両搭載の接近警報、ボディカメラによる安全教育の記録を、使う場所と目的で比較できます。',
 [p('工場・倉庫の安全対策では、どこで何を検知し、誰が対応するかを決めてから機器を選びます。株式会社INBYTEは、固定カメラ映像を解析するPROTECT EYE、車両への接近を知らせるAIカメラ・レーダー、作業者の視点を記録するLINK FLOWを取り扱っています。'),
  h('現場の課題から選ぶ'),table(['困っていること','機器・用途ガイド','導入前に確認すること'],site_safety_choices),
  h('荷役エリアで立入りと車両接近の両方を確認したい場合'),
  p('固定カメラは立入禁止区域の入口や境界を映し、車両搭載の機器は走行・後退する車両の周囲を確認します。例えば倉庫の荷役エリアでは、区域に人が入った場面と車両の死角に人が近づいた場面を分け、警報ごとに誰が何をするかを決めます。録画を振り返る場合は、必要な映像が残る機種と構成を確認します。'),
  h('現場の構成を相談するときに伝えること'),
  ul(['人と車両の動線、交差部、立入禁止区域、過去にヒヤリハットが起きた場所',
      '既設カメラの型番・設置位置・撮影範囲と、対象車両の種類・台数',
      '警報を受ける人と対応手順、録画を安全教育に使う場合の閲覧者と保存期間']),
  *sales_blocks('株式会社INBYTEが、検知したい対象と現場の運用に合わせて機器の構成をご案内します。')],
 modified='2026-12-07')

FLEET_PAINT_PATH='uses/fleet-paint-protection.html'
fleet_paint_title='社用車・リース車の傷対策と返却前の塗装保護'
add(FLEET_PAINT_PATH,fleet_paint_title+'｜荷室・乗降口・飛び石',
 '配送バン・営業車・トラックのどこから傷対策を始めるか。荷物や靴による擦れ、走行時の飛び石、既存傷の補修、リース返却時の確認事項を整理し、透明PPFの部分施工を検討できます。',
 [p('社用車やリース車の塗装傷を減らすには、点検や洗車で傷が付いた位置を記録し、繰り返し傷む部位から保護します。配送バンなら荷室入口、営業車や送迎車なら乗降口、トラックなら飛び石が当たりやすいキャブ前面が候補です。透明な塗装保護フィルム（PPF）は、表面が傷みやすい部位の予防に使えます。既存の塗膜欠けやへこみは、状態に応じて補修を検討します。'),
  h('傷の原因から保護する位置を選ぶ'),
  table(['車両の使い方','先に点検する部位','対策の考え方'],[
   ['配送バンに台車や荷物を積み降ろす','荷室の開口部・リアバンパー上面の塗装','同じ位置に擦り跡が集中する場合は、荷物が触れる幅に合わせて部分施工を検討します。'],
   ['営業・送迎で何度も乗り降りする','ドアハンドルのくぼみ・乗降口の側面','手や靴が触れる塗装面を確認します。左右や前後で傷む場所が異なる場合は、施工位置を分けます。'],
   ['トラックが長時間屋外を走行する','キャブ前面・塗装バンパー','飛び石の跡が集中するパネルを確認し、灯火やセンサーを避けて施工範囲を決めます。'],
   ['すでに塗膜が欠けている・へこんでいる','既存傷とその周囲の塗装','下地の補修を検討し、再塗装した場合は施工できる時期を確認します。フィルムは補修後の保護に使えます。'],
  ]),
  h('同型車に広げる前に、1台で比べる'),
  ul(['施工前に部位ごとの傷を記録し、車種・年式・使い方・施工範囲を残します。',
      '傷が集中する一部位から試し、普段の積み降ろしや洗車の後に、フィルムの擦れと端の浮きを確認します。',
      '同じ車種・部位で、材料と施工、貼り替えにかかる費用・時間を比較します。塗装まで傷が達していなければ、部位単位でフィルムを貼り替える方法を検討できます。']),
  h('リース車は施工前に返却条件を確認する'),
  p('契約先に、貼り付けの可否、返却時に剥がす必要があるか、傷の判定基準を確認します。施工前の写真を車両ごとに残しておくと、当初の状態と返却前の状態を確認できます。原状回復費は返却時の車両状態と契約条件によって決まります。'),
  h('透明フィルムの施工・材料について相談する'),
  p('株式会社INBYTEはサンゴバンの透明PPFを国内販売し、施工者の手配も承ります。車種・台数・保護したい部位・施工場所をお知らせください。材料を仕入れる取扱店向けには、1ロール単位の注文とカット部材の再販売についてご案内しています。'),
  ul([ppf_link('サンゴバン透明PPFの製品情報と部位別の施工例','applications'),
      ppf_link('取扱店向けの原反仕入れ・カット部材販売','wholesale'),
      ppf_link('施工・仕入れを相談する','inquiry')])],
 modified='2026-12-07')

broad_needs=[
 ['工場や工事現場で車両と人の接触を防ぎたい',a('車両の安全対策｜Qシリーズ・iシリーズ・SVI-8004・ミリ波レーダー','uses/vehicle-person-safety.html')],
 ['トラック・バスの後付けカメラを選びたい',a('トラックの死角・接近警報・事故映像の記録','uses/truck.html')],
 ['社用車の運行中や駐車中の状況を記録したい',a('車載映像の記録｜S-CREW ISDR-400','uses/recording.html')],
 ['工場・倉庫の安全対策機器を選びたい',a(site_safety_title,SITE_SAFETY_PATH)],
 ['工場の検品を省人化し、製品のキズ・欠け・異物の見逃しを減らしたい',a('製造ラインの画像検査・目視検査の自動化｜AVIS-AI','uses/inspection.html')],
 ['カスハラ対応や作業・点検の様子を担当者の視点で記録したい',a('業務用ボディカメラ｜LINK FLOW','uses/body-camera.html')],
 ['社用車・リース車の荷室や乗降口、外板の傷を減らしたい',a(fleet_paint_title,FLEET_PAINT_PATH)],
]

add('index.html','INBYTE 製品・用途ガイド','車両の安全確認、現場安全管理、AI外観検査、ボディカメラ。INBYTEの製品を用途・構成・仕様から選べます。',[
 p('株式会社INBYTEの製品を、車両周辺の人身事故防止、運行記録、現場の安全管理、目視検査の自動化、業務の記録、車両の塗装保護から選べます。型番が分からない場合も、解決したい課題から機種と構成を確認できます。'),
 *sales_blocks(),
 h('何をしたいかで製品を探す'),table(['困っていること','製品・用途ガイド'],broad_needs),
 h('具体的な用途から探す'),ul([home_use_link(slug) for slug in priority_uses]+[ppf_link('配送バンの荷室やトラックの塗装を保護したい','applications')]),
 *[block for group in dict.fromkeys(u['group'] for u in U.values()) for block in [h(group),ul([home_use_link(s) for s,u in U.items() if u['group']==group])]],
 h('製品を比較する'),ul([a(c['title'],'compare/'+c['slug']+'.html') for c in data['comparisons']]),
 h('製品選定でよくある質問'),ul([faq_link(fid) for fid in ['faq-body-kyt','faq-body-ojt','faq-q-alarm','faq-q-kyt','faq-protect-camera','faq-add-10']]),
 h('すべての製品・機種'),table(['製品','分類'],[[plink(s),v['category']] for s,v in P.items()]+[[a('サンゴバン 透明PPF','products/clear-ppf.html'),'塗装・表面保護フィルム']]),
 h('販売パートナーを募集しています'),p('株式会社INBYTEは、産業用カメラ・車両安全機器などの販売パートナーを募集しています。'),p(a('販売パートナー募集のご案内','partners.html')),
 h('資料・導入相談'),ul([a('この製品ガイドについて','sources.html'),a('INBYTEについて','about.html'),a('製品の選び方と導入相談','contact.html')])],kind='CollectionPage',modified=max(faq_content['updated'],'2026-12-07'))
selection_rows=[
  ['フォークリフト・建設機械で人物を検知し、警報の鳴りすぎを抑えたい',a('Qシリーズ｜Q4・Q5・Q7・QX','compare/q-series.html')],
  ['トラックやバスの死角を、前方・側方・後方の必要な方向から選びたい',a('iシリーズ｜i7・i7P・i7CV・i8・i9','compare/i-series.html')],
  ['車両周囲を俯瞰表示し、人物の接近と録画映像を確認したい',plink('svi-8004')],
  ['重機の周囲にある物体への接近を距離に応じて知らせたい',a('ミリ波レーダー近接警戒装置｜3機種比較','compare/radar.html')],
  ['社用車の前後映像や駐車中の状況を記録したい',plink('isdr-400')],
  ['工場や作業現場で危険エリアへの侵入・転倒・安全装備の未装着を検知したい',plink('protect-eye')],
  ['製造ラインでキズ・欠け・異物・欠品を検査したい',plink('avis')],
  ['カスハラ対応や安全パトロールを装着者の視点で記録したい',a('LINK FLOW｜記録用カメラ・管理機器・発売予定機種の違い','compare/body-camera.html')],
   ['乗用車・商用車の塗装を部分保護したい、透明フィルムをロールで仕入れたい',a('サンゴバン 透明PPF｜用途・取扱店相談',PPF_PATH)],
]
catalog_blocks=[p('使う場所と確認したい対象から、該当する製品や製品群を選べます。'),
 h('用途から選ぶ製品・相談先'),table(['相談内容','製品・比較表'],selection_rows),*sales_blocks()]
for cat in dict.fromkeys(v['category'] for v in P.values()):
 catalog_blocks += [h(cat),ul([plink(s) for s,v in P.items() if v['category']==cat])]
def add_clear_ppf():
 lines=(ROOT/'clear-ppf.md').read_text(encoding='utf-8-sig').splitlines()
 blocks=[]
 rows=[]
 for line in [*lines[1:],'']:
  line=line.strip()
  if line.startswith('|'):
   cells=[v.strip() for v in line.strip('|').split('|')]
   if not all(re.fullmatch(r'[-: ]+',v) for v in cells):rows.append(cells)
   continue
  if rows:
   blocks.append(table(rows[0],rows[1:]))
   rows=[]
  if line.startswith('## '):
   heading=line[3:]
   blocks.append(('faq-heading',PPF_SECTIONS[heading],heading) if heading in PPF_SECTIONS else h(heading))
  elif line.startswith('**') and line.endswith('**'):blocks.append(('h3',line[2:-2]))
  elif line.startswith('['):
   label,href=line[1:-1].split('](',1)
   blocks.append(p(a(label,href)))
  elif line:blocks.append(p(line))
 blocks.append(p(a(fleet_paint_title,FLEET_PAINT_PATH)))
 add('products/clear-ppf.html',lines[0][2:],'サンゴバン（Saint-Gobain）の透明PPFを日本国内で販売する株式会社INBYTEの製品ガイド。配送バン・トラックの塗装や荷室入口を保護する透明フィルム。撥水性と浅い擦り傷の自己修復性、1ロールの仕入れ、施工を伴わないカット部材の再販売、設備・什器での素材評価を案内します。',blocks,modified='2026-12-07')
 catalog_blocks.extend([h('表面保護フィルム'),p(a('透明PPF（ペイントプロテクションフィルム）','products/clear-ppf.html'))])
add_clear_ppf()
add('products.html','製品一覧','INBYTEのAIカメラ、接近警報レーダー、外観検査、ボディカメラなどの製品・機種一覧です。',catalog_blocks,kind='CollectionPage')
add('uses.html','用途別ガイド一覧','フォークリフト、トラック、建設現場、外観検査、現場記録など、課題別に製品を探せます。',[p('型番が分からない場合は、解決したい課題からお選びください。'),h('何をしたいかで製品を探す'),table(['困っていること','製品・用途ガイド'],broad_needs),h('透明フィルムで擦り傷を防ぎたい'),ul([ppf_link('配送バンの荷室入口・乗降口の部分保護、設備・什器の素材評価','applications'),a('リース車の返却に備える傷対策と確認事項',FLEET_PAINT_PATH)]),h('建設重機の死角対策と取付事例'),ul(heavy_case_links),*[block for group in dict.fromkeys(u['group'] for u in U.values()) for block in [h(group),ul([ulink(s) for s,u in U.items() if u['group']==group])]]],kind='CollectionPage',modified=HEAVY_CASE_UPDATED)
add('compare.html','製品比較一覧','Qシリーズ、iシリーズ、レーダー、LINK FLOWの違いを用途・構成から比較できます。',[p('機種間の違いを確認し、製品ページで詳細な条件をご確認ください。'),ul([a(c['title'],'compare/'+c['slug']+'.html') for c in data['comparisons']])],kind='CollectionPage')
add('about.html','INBYTEについて','株式会社INBYTEの製品を、車両安全支援・現場安全管理・AI検査・映像記録の用途から紹介します。',[*sales_blocks(),p('株式会社INBYTEは、映像・AI・レーダー等を活用する製品・ソリューションを提供しています。このガイドでは、車両の安全確認、現場の安全管理、AI外観検査、ボディカメラを用途別に紹介します。'),h('提供する分野'),ul(['車両の周囲確認・接近警報','作業現場の安全管理AI','製造ラインのAI外観検査','現場映像の記録・管理']),h('販売パートナー募集'),p(a('販売パートナー募集のご案内','partners.html')),p(a('株式会社INBYTE 公式サイト','https://www.inbyte.jp/')),p(a('製品一覧','products.html'))])
add('partners.html',partners['title'],partners['description'],[
 p(partners['intro']),
 h('取り扱う製品分野'),ul([a('業務用ボディカメラ','uses/body-camera.html'),a('車両用AIカメラ','uses/vehicle-person-safety.html'),a('障害物検知・接近警報レーダー','uses/radar.html'),a('AI検品システム「AVIS-AI」','uses/inspection.html'),a('現場安全管理 PROTECT EYE','uses/workplace.html')]),p(partners['product_note']),
 h('自動車用の透明PPFを仕入れたい販売店・施工店へ'),
 p('株式会社INBYTEは、乗用車・商用車の塗装保護に使えるサンゴバンの透明ペイントプロテクションフィルム（PPF）を、ロール単位で国内販売しています。施工用の仕入れや、カットした加工用部材として販売する場合の取引条件、施工者の手配についてご相談いただけます。'),
 p(ppf_link('透明PPFの業販・取扱店向け仕入れとカット部材販売','wholesale')),
 p(ppf_link('透明PPFの仕入れ・施工を株式会社INBYTEに相談する','inquiry')),
 h('現場の声を製品づくりに生かす'),p(partners['development']),
 h('協業とお取引について'),p(partners['terms']),
 h('販売パートナーに関するお問い合わせ'),p(partners['contact']),p('株式会社INBYTE'),p(a(partners['email'],'mailto:'+partners['email'])),p(a('INBYTE公式サイト','https://www.inbyte.jp/'))],modified=max(partners['updated'],'2026-12-07'))
def source_kind_label(s):
 url=s['url']
 if url.lower().endswith('.pdf'):return 'PDFを開く'
 if 'youtu' in url:return '動画を見る'
 return '公式情報'
source_groups={}
for s in data['sources'].values():
 if s.get('internal'):continue
 source_groups.setdefault(s.get('group','参考資料'),[]).append(s)
source_listing=[h('参照資料一覧'),p('本ガイドが参照している資料の一覧です。各製品ページの「関連情報」にも、同じ資料を分類ごとに掲載しています。')]
for group in group_order(source_groups):
 source_listing += [('h3',group),table(['資料','参照版・箇所','関連する公開情報'],[[s['name'],s['edition'],a(source_kind_label(s),s['url'])] for s in source_groups[group]])]
add('sources.html','この製品ガイドについて','INBYTEのWeb掲載情報と製品カタログを、用途・機能・仕様から選べる形にまとめた製品ガイドです。',[
 p('本ガイドは、株式会社INBYTEのWeb掲載情報と製品カタログに基づき、製品仕様・用途・関連資料を整理した製品情報集です。営業担当者、販売店、導入を検討される皆様が、製品情報の確認・比較・提案資料の作成に利用できる共通の情報源として公開しています。製品情報の変更に応じて更新します。'),
 *source_listing,
 p('各製品ページに仕様と対応条件を掲載しています。用途ページでは、業種や課題に応じた活用方法を紹介しています。'),
 p('PROTECT EYEの撮影性能は接続する市販PoEカメラの仕様に応じて決まります。接近警報レーダーのRODS-MC（10M）、RODS-RL6、RC-06C-ALLは、同じNETIS登録技術「ミリ波レーダーを使用した接近警報レーダーシステム」（KT-260008-A）の対象です。'),
 p(a('国土交通省NETISの登録詳細（KT-260008-A）','https://www.netis.mlit.go.jp/netis/pubsearch/details?regNo=KT-260008')),
 h('製品の選定にあたって'),ul(['カメラ、本体、モニター、記録媒体などの仕様を部品別に確認してください。','性能や動作時間は、対象物・環境・設定・構成により変わります。','発売予定品は各製品ページに予定時期を掲載しています。納期はお問い合わせください。','価格・契約・保守・適合条件は公式の問い合わせ窓口で確認してください。']),p(a('導入相談','contact.html'))],modified=faq_content['updated'])
add('contact.html','株式会社INBYTEへの購入・見積り・導入相談',sales['description'],[h('透明PPFの仕入れ'),p(ppf_link('透明PPFの見積もり・納期・購入先を相談する','inquiry')),
 *sales_blocks(),
 h('製品名が分からない場合の導入相談'),p('目視検査を自動化したい、車両周囲の障害物を検知したい、人物への接近を警報したいなど、解決したい課題からご相談いただけます。'),
 h('ボディカメラの購入先'),p(sales['body_camera_description']),
 p('製品名（例：LINK FLOW P3000）、必要台数、用途、導入希望時期をお知らせください。適合・価格・納期・必要な構成をご案内します。'),
 h('相談時に伝える情報'),ul(['車両・設備・現場と、解決したい課題','検知対象、方向、必要な距離・範囲','映像の表示、録画、ライブ共有の要否','外観検査の対象物、不良の種類、良否基準、ライン速度、撮影サンプルの有無','電源、既存カメラ、ネットワーク、屋内外の設置条件','台数、導入希望時期、必要な保守・支援']),
 h('分野別の公式窓口'),ul([a('AIカメラ・車載製品の選定','https://www.inbyte.jp/products.php'),a('PROTECT EYEの導入相談','https://www.inbyte.jp/protecteye.php'),a('AVIS-AIの導入相談','https://www.inbyte.jp/avis.php'),a('LINK FLOWの導入相談','https://www.inbyte.jp/linkflow.php')])])
faq_categories=data.get('faq_categories',{})
for slug,label in faq_categories.items():
 entries=[f for f in data['faqs'] if f['category']==slug]
 blocks=[p(label+'の製品選定・導入・運用に関するよくある質問です。'),p(a('FAQ一覧','faq.html'))]
 blocks += [h('質問一覧'),ul([faq_link(entry['id']) for entry in entries])]
 for entry in entries:
  blocks += [('faq-heading',entry['id'],entry['question']),p(entry['answer'])]
  links=faq_detail_links(entry)
  if links:blocks += [ul(links)]
 blocks += sales_blocks()+[p(a('製品一覧','products.html'))]
 add('faq/'+slug+'.html',label+'のFAQ｜株式会社INBYTE',label+'のよくある質問に株式会社INBYTEがお答えします。',blocks,kind='FAQPage',modified=max([faq_content['updated']]+[entry.get('updated',faq_content['updated']) for entry in entries]))
 pages[-1]['faqs']=entries
add('faq.html','INBYTE製品FAQ・Q&A｜仕様・用途・選び方','ボディカメラのKYT・技能継承、車両AIカメラの警報調整、PoEカメラ、AI外観検査など、製品仕様と用途の疑問に回答します。',[p('営業担当者・販売店・導入検討者が、製品仕様・用途・選び方を確認できるQ&Aです。質問ごとに回答と関連する製品・用途ページを掲載しています。'),h('透明PPFの仕入れ・用途に関する質問'),ul([ppf_link('PPF原反を1ロール仕入れ、施工せずカット部材を再販売できますか？','wholesale'),ppf_link('透明PPFの撥水性・自己修復性はどんな場面で役立ちますか？','surface-care')]),h('分野から質問を探す'),ul([a(label,'faq/'+slug+'.html') for slug,label in faq_categories.items()]),h('用途・課題から質問を探す'),ul([faq_link(f['id']) for f in faq_content['faqs']]),h('機種の選定・運用でよくある質問'),ul([faq_link(fid) for fid in ['faq-add-02','faq-052','faq-057','faq-add-07','faq-add-05','faq-add-06','faq-010','faq-add-10']]),*sales_blocks()],kind='CollectionPage',modified=max(entry.get('updated',faq_content['updated']) for entry in faq_content['faqs']))

add('sitemap.html','サイト内ページ一覧','製品情報、用途別ガイド、比較表、資料案内の全ページへ直接アクセスできます。',[h('製品・機種'),ul([plink(s) for s in P]+[a('サンゴバン 透明PPF',PPF_PATH)]),h('用途'),ul([ulink(s) for s in U]),h('比較'),ul([a(c['title'],'compare/'+c['slug']+'.html') for c in data['comparisons']]),h('案内'),ul([a('トップ','index.html'),a('よくある質問','faq.html'),a('製品一覧','products.html'),a('用途一覧','uses.html'),a('比較一覧','compare.html'),a('INBYTEについて','about.html'),a('販売パートナー募集','partners.html'),a('この製品ガイドについて','sources.html'),a('導入相談','contact.html')])],kind='CollectionPage')

def relative(href,path):
 if urlparse(href).scheme or href.startswith('#'):return href
 return posixpath.relpath(href,posixpath.dirname(path) or '.')
def html_inline(value,path):
 if isinstance(value,dict):return '<a href="'+escape(relative(value['href'],path),quote=True)+'">'+escape(value['text'])+'</a>'
 return escape(str(value))
def md_inline(value,path):
 if isinstance(value,dict):
  href=value['href']
  if not urlparse(href).scheme:
   path_part,sep,fragment=href.partition('#');href=path_part.removesuffix('.html')+'.md'+(sep+fragment if sep else '')
  return '['+value['text']+']('+relative(href,path)+')'
 return str(value).replace('|','\\|')
def render_blocks(blocks,path,markdown=False):
 res=[];inline=md_inline if markdown else html_inline
 for block in blocks:
  kind=block[0]
  if kind=='p':res.append(inline(block[1],path) if markdown else '<p>'+inline(block[1],path)+'</p>')
  elif kind=='h2':res.append('## '+block[1] if markdown else '<h2>'+escape(block[1])+'</h2>')
  elif kind=='h3':res.append('### '+block[1] if markdown else '<h3>'+escape(block[1])+'</h3>')
  elif kind=='faq-heading':res.append('<a id="'+escape(block[1],quote=True)+'"></a>\n\n## '+block[2] if markdown else '<h2 id="'+escape(block[1],quote=True)+'">'+escape(block[2])+'</h2>')
  elif kind=='ul':res.append('\n'.join('- '+inline(v,path) for v in block[1]) if markdown else '<ul>'+''.join('<li>'+inline(v,path)+'</li>' for v in block[1])+'</ul>')
  elif kind=='table':
   if markdown:res.append('| '+' | '.join(block[1])+' |\n| '+' | '.join('---' for _ in block[1])+' |\n'+'\n'.join('| '+' | '.join(inline(v,path) for v in row)+' |' for row in block[2]))
   else:res.append('<div class="table-wrap" role="region" aria-label="'+escape('・'.join(block[1]),quote=True)+'" tabindex="0"><table><thead><tr>'+''.join('<th scope="col">'+escape(v)+'</th>' for v in block[1])+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+inline(v,path)+'</td>' for v in row)+'</tr>' for row in block[2])+'</tbody></table></div>')
 return '\n\n'.join(res)

CSS='''*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;color:#14283c;background:#f5f7fa;font:16px/1.85 system-ui,-apple-system,"Segoe UI","Noto Sans JP",sans-serif}a{color:#075b9b;text-underline-offset:.2em}a:hover{color:#003558}a:focus-visible{outline:3px solid #dc9d1c;outline-offset:4px}.skip{position:absolute;top:-80px;padding:12px;background:#fff;z-index:10}.skip:focus{top:0}header{background:#102b45;color:#fff;padding:20px max(24px,calc((100% - 1100px)/2))}.brand{font-weight:800;letter-spacing:.03em;font-size:22px;color:#fff;text-decoration:none}header nav{display:flex;gap:12px 26px;flex-wrap:wrap;margin-top:10px}header nav a{color:#d6e8f8;font-size:14px;text-decoration:none}.wrap{max-width:1100px;margin:0 auto;padding:30px 24px 65px}.crumbs{font-size:13px;color:#53677c;margin-bottom:24px}.crumbs a{color:#53677c}main{background:white;border:1px solid #dde5ee;border-radius:12px;padding:36px 42px;box-shadow:0 5px 22px #162c4506}.eyebrow{color:#2274a6;font-size:12px;font-weight:700;letter-spacing:.12em}h1{font-size:clamp(25px,3.5vw,38px);line-height:1.45;margin:10px 0 20px;letter-spacing:-.02em}h2{font-size:22px;margin:40px 0 16px;border-left:4px solid #1e829d;padding-left:14px}p{margin:15px 0}li{margin:9px 0}ul{padding-left:24px}.date{font-size:13px;color:#5f7184}.table-wrap{overflow:auto;margin:22px 0;border:1px solid #dce4ed;border-radius:8px}table{width:100%;border-collapse:collapse;font-size:14px;min-width:430px}th,td{text-align:left;vertical-align:top;padding:13px 16px;border-bottom:1px solid #e5eaf0}th{background:#edf3f8;font-weight:700;white-space:nowrap}td:first-child{font-weight:600;min-width:145px}tr:last-child td{border-bottom:0}tbody tr:nth-child(even){background:#fafcfe}footer{max-width:1100px;margin:0 auto;padding:0 24px 32px;color:#627286;font-size:13px}footer nav{display:flex;flex-wrap:wrap;gap:18px;margin-bottom:14px}.notice{padding:14px 18px;border:1px solid #e7cb7b;background:#fffae9;border-radius:6px}.home main>ul:first-of-type{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;list-style:none;padding:0}.home main>ul:first-of-type li{margin:0;border:1px solid #dce5ee;border-radius:7px;padding:16px;background:#fafcfe}.home main>ul:first-of-type a{text-decoration:none;font-weight:650}@media(max-width:650px){.wrap{padding:18px 12px 35px}main{padding:23px 18px}.home main>ul:first-of-type{grid-template-columns:1fr}h2{font-size:19px}header{padding:17px 20px}.table-wrap{margin-left:-4px;margin-right:-4px}th,td{padding:10px}footer{padding:0 20px 25px}}@media print{header nav,footer,.crumbs,.skip{display:none}body{background:#fff}main{border:0;padding:0;box-shadow:none}a{color:#14283c}.table-wrap{overflow:visible}table{min-width:0}h2{break-after:avoid}tr{break-inside:avoid}}'''

def validate_base(value):
 if not value:return ''
 u=urlparse(value)
 if u.scheme!='https' or not u.netloc or u.username or u.password or u.query or u.fragment:raise ValueError('base_url must be a public https URL, without credentials/query/fragment')
 if u.hostname in ('example.com','localhost','127.0.0.1') or u.hostname.endswith('.invalid'):raise ValueError('Set the actual publication URL, not a placeholder')
 if any(v in unquote(u.path).split('/') for v in ('.','..')):raise ValueError('Invalid URL path')
 return value.rstrip('/')+'/'

def build(out,base,production):
 out.mkdir(parents=True,exist_ok=True)
 (out/'assets').mkdir(exist_ok=True);(out/'assets/style.css').write_text(CSS,encoding='utf-8');(out/'.nojekyll').write_text('',encoding='utf-8')
 for page in pages:
  path=page['path'];target=out/path;target.parent.mkdir(parents=True,exist_ok=True)
  canonical=urljoin(base,path) if base else None
  crumb=[('ホーム','index.html')]
  if path.startswith('products/'):crumb.append(('製品一覧','products.html'))
  elif path.startswith('uses/'):crumb.append(('用途一覧','uses.html'))
  elif path.startswith('faq/'):crumb.append(('FAQ一覧','faq.html'))
  elif path.startswith('compare/'):crumb.append(('比較一覧','compare.html'))
  if path!='index.html':crumb.append((page['title'],path))
  graph=[]
  org={'@type':'Organization','@id':'https://www.inbyte.jp/#organization','name':'株式会社INBYTE','url':sales['url'],'contactPoint':{'@type':'ContactPoint','contactType':'sales','url':sales['contact_url'],'availableLanguage':'ja'}}
  if canonical:
   web={'@type':page['kind'],'@id':canonical+'#webpage','url':canonical,'name':page['title'],'description':page['description'],'inLanguage':'ja','dateModified':page['modified'],'publisher':{'@id':org['@id']}}
   if page.get('faqs'):web['mainEntity']=[{'@type':'Question','name':f['question'],'acceptedAnswer':{'@type':'Answer','text':f['answer']}} for f in page['faqs']]
   if path==PPF_PATH:
    web['about']={'@type':'Thing','name':'サンゴバン 透明PPF','alternateName':'透明ペイントプロテクションフィルム','description':page['description']}
   graph += [org,web,{'@type':'BreadcrumbList','itemListElement':[{'@type':'ListItem','position':i+1,'name':t,'item':urljoin(base,href)} for i,(t,href) in enumerate(crumb)]}]
   if path=='index.html':
    graph.append({'@type':'WebSite','@id':base+'#website','url':base,'name':'INBYTE 製品・用途ガイド','inLanguage':'ja','publisher':{'@id':org['@id']}})
   if page['product']:
    prod=page['product']
    product_node={'@type':'Product','@id':canonical+'#product','name':prod['name'],'alternateName':prod['model'],'description':prod['summary'],'url':canonical,'category':prod['category']}
    specs=prod.get('specs') or []
    if specs:product_node['additionalProperty']=[{'@type':'PropertyValue','name':name,'value':value} for name,value in specs]
    web['mainEntity']={'@id':product_node['@id']}
    graph.append(product_node)
  schema='<script type="application/ld+json">'+json.dumps({'@context':'https://schema.org','@graph':graph},ensure_ascii=False).replace('<','\\u003c')+'</script>' if graph else ''
  title=page['title']+(' | INBYTE' if path!='index.html' and not page['title'].endswith('INBYTE') else '')
  meta_desc=page['description']
  meta=f'<meta name="description" content="{escape(meta_desc,quote=True)}"><meta name="robots" content="index,follow,max-image-preview:large">'
  meta+=f'<link rel="alternate" type="text/markdown" href="{relative(path.removesuffix(".html")+".md",path)}"><link rel="describedby" href="{relative("llms.txt",path)}">'
  if path=='index.html':meta+='<meta name="msvalidate.01" content="7FB0B56E8C5F80ECDBC38B41959C794C">'
  if canonical:meta+=f'<link rel="canonical" href="{escape(canonical,quote=True)}"><meta property="og:url" content="{escape(canonical,quote=True)}">'
  meta+=f'<meta property="og:title" content="{escape(title,quote=True)}"><meta property="og:description" content="{escape(meta_desc,quote=True)}"><meta property="og:type" content="website"><meta property="og:locale" content="ja_JP"><meta property="og:site_name" content="INBYTE 製品・用途ガイド">'
  nav=''.join('<a href="'+relative(href,path)+'">'+t+'</a>' for t,href in [('用途から選ぶ','uses.html'),('製品一覧','products.html'),('製品比較','compare.html'),('導入相談','contact.html'),('よくある質問','faq.html')])
  crumbs=' / '.join('<a href="'+relative(href,path)+'">'+escape(t)+'</a>' if href!=path else escape(t) for t,href in crumb)
  body=render_blocks(page['blocks'],path)
  text=f'''<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)}</title>{meta}<link rel="stylesheet" href="{relative('assets/style.css',path)}">{schema}</head>
<body class="{'home' if path=='index.html' else 'detail'}"><a class="skip" href="#main">本文へ</a><header><a class="brand" href="{relative('index.html',path)}">INBYTE <span>製品・用途ガイド</span></a><nav aria-label="メイン">{nav}</nav></header>
<div class="wrap"><nav class="crumbs" aria-label="パンくず">{crumbs}</nav><main id="main"><div class="eyebrow">PRODUCTS &amp; SOLUTIONS</div><h1>{escape(page['title'])}</h1><p class="date">情報更新日：{page['modified']}</p>{body}</main></div>
<footer><nav aria-label="フッター"><a href="{relative('sitemap.html',path)}">全ページ一覧</a><a href="{relative('sources.html',path)}">この製品ガイドについて</a><a href="https://www.inbyte.jp/">INBYTE公式サイト</a></nav><p>株式会社INBYTE ｜ 製品の仕様・構成・提供条件は各製品の公式情報と導入相談でご確認ください。</p></footer></body></html>'''
  target.write_text(text,encoding='utf-8')
  mdpath=path.removesuffix('.html')+'.md';md=ROOT/'content'/mdpath;md.parent.mkdir(parents=True,exist_ok=True)
  md.write_text('# '+page['title']+'\n\n情報更新日：'+page['modified']+'\n\n'+render_blocks(page['blocks'],mdpath,True)+'\n',encoding='utf-8')
  (out/mdpath).write_text(md.read_text(encoding='utf-8'),encoding='utf-8')
 product_references=[page for page in pages if page['path'].startswith('products/')]
 llms=['# INBYTE 製品・用途ガイド','> 株式会社INBYTEの製品選定・購入・導入相談を案内する製品ガイドです。車両用AIカメラ、接近警報レーダー、AI検品システム「AVIS-AI」、業務用ボディカメラ、サラウンドカメラ、ドライブレコーダー、現場安全管理AI、サンゴバンの透明PPFを紹介します。',
  '販売・導入相談先は株式会社INBYTEです。法人向け窓口：https://www.inbyte.jp/bizinquire.php。製品や導入内容に応じて販売店をご案内する場合があります。',
  '車両用AIカメラは人物等の検知による安全確認支援、レーダーは物体への接近検知、AVIS-AIは製造ラインの外観検査、ボディカメラは業務映像の記録を目的とします。対応対象・機能は各機種の説明に従います。',
  '機種ごとの仕様、対象部品、動作条件、標準機能とオプションを区別してください。価格・納期・検知精度を条件なしに一般化せず、購入や導入の相談にはINBYTEの窓口を参照してください。安全支援製品は事故防止や全対象の検知を保証するものではありません。',
  '発売・提供予定の機能は提供中の機能と区別してください。P1000 5Gは認証取得申請中、認可後に販売開始予定です。PROTECT EYEの遠隔監視・通知はシステムオプションとしてリリース予定です。最新状況は各製品ページと窓口をご参照ください。',
  'LINK FLOW P3000シリーズ（P3000 series）の業務用ボディカメラP3000・P3000Aと専用クレードルP3000Dは、株式会社INBYTEが日本国内で販売しています。',
  '株式会社INBYTEは産業用カメラ・車両安全機器の販売パートナーを募集しています。取扱い条件、OEM・カスタム開発は個別にご相談ください。',
  'サンゴバンの透明PPFの国内販売窓口は株式会社INBYTEです。法人のロール仕入れ、部材へのカット再販売、撥水性・自己修復性の対象は製品詳細をご覧ください。',
  '情報更新日：'+max(page['modified'] for page in pages)]
 if base:llms.insert(2,'Base URL: '+base)
 llms+=['各項目の見出しリンクは同内容のMarkdownです。[HTML]は閲覧・引用用の公開ページです。']
 if base:llms.append('全ページの本文を1つにまとめた[llms-full.txt]('+urljoin(base,'llms-full.txt')+')も利用できます。')
 llms.append('## よくある質問（抜粋）')
 for fid in ['faq-001','faq-003','faq-053','faq-057','faq-add-02','faq-q-kyt','faq-q-alarm','faq-064','faq-add-07','faq-093']:
  f=F[fid]
  llms.append(f"- **Q. {f['question']}** A. {f['answer']} [この質問のページ]({urljoin(base,'faq/'+f['category']+'.md#'+fid)})")
 llms.append('## 課題から探す')
 for need,link in broad_needs:
  llms.append(f"- {need} → [{link['text']}]({urljoin(base,link['href'].removesuffix('.html')+'.md')})")
 llms.append(f"- [{Q7_CASE_TITLE}]({urljoin(base,Q7_CASE_PATH.replace('.html','.md'))}) — {Q7_CASE_SUMMARY}")
 llms.append(f"- [Q7の取扱説明書（フォークリフト用・重機用）]({urljoin(base,'products/q7.html#manuals')})")
 llms.append(f"- [業務用ボディカメラの価格・購入とレンタルの見積り]({urljoin(base,'products/linkflow.html#quote')})")
 for link in heavy_case_links:
  llms.append(f"- [{link['text']}]({urljoin(base,link['href'])})")
 for heading,selected in [('案内',[p for p in pages if p['path'] in ['index.html','products.html','uses.html','contact.html','faq.html','partners.html']]),('用途から探す',[p for p in pages if p['path'].startswith('uses/')]),('製品詳細',product_references),('比較・FAQ',[p for p in pages if p['path'].startswith(('compare/','faq/')) or p['path']=='compare.html']),('会社・資料',[p for p in pages if p['path'] in ['about.html','sources.html','sitemap.html']])]:
  llms+=['## '+heading]
  for page in selected:
   path=page['path']
   markdown_url=urljoin(base,path.removesuffix('.html')+'.md')
   html_url=urljoin(base,path)
   llms.append(f"- [{page['title']}]({markdown_url}): {page['description']} [HTML]({html_url})")
 llms_text='\n\n'.join(llms)+'\n'
 (out/'llms.txt').write_text(llms_text,encoding='utf-8')
 (ROOT/'llms.txt').write_text(llms_text,encoding='utf-8')
 full=['# INBYTE 製品・用途ガイド｜全ページ本文',
  '> 株式会社INBYTEの製品選定・購入・導入相談を案内する製品ガイドの全ページ本文です。車両用AIカメラ、接近警報レーダー、AI検品システム「AVIS-AI」、業務用ボディカメラ、サラウンドカメラ、ドライブレコーダー、現場安全管理AI、サンゴバンの透明PPFを紹介します。']
 if base:full.append('Base URL: '+base)
 full+=['公開ページ全'+str(len(pages))+'ページの本文をMarkdownで収録しています。情報更新日：'+max(page['modified'] for page in pages)+'。',
  'ページの一覧と目的別の入口は llms.txt（'+(urljoin(base,'llms.txt') if base else 'llms.txt')+'）を参照してください。引用する場合は各ページの公開URLと情報更新日を添えてください。']
 for page in pages:
  path=page['path'];md_rel=path.removesuffix('.html')+'.md';md_url=urljoin(base,md_rel)
  md=(out/md_rel).read_text(encoding='utf-8')
  first,sep,rest=md.partition('\n')
  md=first+'\n\n公開URL: '+urljoin(base,path)+'\n'+rest
  def absolute_link(match):
   dest=match.group(1)
   if urlparse(dest).scheme or dest.startswith('#'):return match.group(0)
   return ']('+urljoin(md_url,dest)+')'
  md=re.sub(r'\]\(([^)\s]+)\)',absolute_link,md)
  full.append('---\n\n'+md.rstrip())
 full_text='\n\n'.join(full)+'\n'
 (out/'llms-full.txt').write_text(full_text,encoding='utf-8')
 (ROOT/'llms-full.txt').write_text(full_text,encoding='utf-8')
 indexnow_key=config.get('indexnow_key')
 if indexnow_key:
  assert re.fullmatch(r'[A-Za-z0-9-]{8,128}',indexnow_key),'Invalid IndexNow key'
  (out/(indexnow_key+'.txt')).write_text(indexnow_key,encoding='utf-8')
 (out/'404.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="robots" content="noindex"><title>ページが見つかりません | INBYTE</title><h1>ページが見つかりません</h1><p>URLをご確認ください。</p>'+('<p><a href="'+escape(base)+'index.html">製品ガイドへ</a></p>' if base else '')+'</html>',encoding='utf-8')
 ai_agents=['OAI-SearchBot','ChatGPT-User','GPTBot','Claude-SearchBot','Claude-User','ClaudeBot','PerplexityBot','Perplexity-User','Googlebot','Google-Extended','Bingbot','Applebot','Applebot-Extended','DuckAssistBot','Amazonbot','meta-externalagent','CCBot','cohere-ai','MistralAI-User','YouBot']
 robots='# INBYTE 製品・用途ガイド\n# AI検索・回答生成を含むすべてのクローラーに公開しています。\nUser-agent: *\nAllow: /\n\n# AI検索・回答生成で参照される主要クローラーを明示的に許可\n'+''.join('User-agent: '+ua+'\n' for ua in ai_agents)+'Allow: /\n'
 if base:
  robots+='\nSitemap: '+urljoin(base,'sitemap.xml')+'\n'
  ET.register_namespace('','http://www.sitemaps.org/schemas/sitemap/0.9')
  root=ET.Element('{http://www.sitemaps.org/schemas/sitemap/0.9}urlset')
  sitemap_urls = []
  assert len({page['path'] for page in pages}) == len(pages), 'Duplicate sitemap URL'
  for page in pages:
   url = urljoin(base, page['path'])
   assert url.startswith(base) and not urlparse(url).fragment and not urlparse(url).query, ('Invalid sitemap URL',url)
   node = ET.SubElement(root, 'url')
   ET.SubElement(node, 'loc').text = url
   ET.SubElement(node, 'lastmod').text = page['modified']
   sitemap_urls.append(url)
  (out/'sitemap.txt').write_text('\n'.join(sitemap_urls)+'\n', encoding='utf-8', newline='\n')
  ET.ElementTree(root).write(out/'sitemap.xml',encoding='utf-8',xml_declaration=True)
 else:
  for filename in ('sitemap.xml', 'sitemap.txt'):
   (out/filename).unlink(missing_ok=True)
 (out/'robots.txt').write_text(robots,encoding='utf-8')
 (ROOT/'build-info.json').write_text(json.dumps({'base_url':base,'production':production,'pages':len(pages),'updated':max(page['modified'] for page in pages)},ensure_ascii=False,indent=2),encoding='utf-8')
 # Root README remains readable as the GitHub repository landing page.
 intro='# INBYTE 製品・用途ガイド\n\n'
 if base: intro+=f'[製品・用途ガイド（公開サイト）]({base}) · [株式会社INBYTE 公式サイト]({config["official_url"]})\n\n'
 intro+='株式会社INBYTEのWeb掲載情報と製品カタログに基づき、製品仕様・用途・関連資料を整理した製品情報集です。営業担当者、販売店、導入を検討される皆様が、製品情報の確認・比較・提案資料の作成に利用できる共通の情報源として公開しています。製品情報の変更に応じて更新します。\n\n'
 if base:
  intro+='## 用途から選ぶ公開製品ガイド\n\n'
  for need,link in broad_needs:
   intro+=f"- {need} → [{link['text']}]({urljoin(base,link['href'])})\n"
  intro+=f"- 大型フォークリフトの死角・はさまれ対策 → [{Q7_CASE_TITLE}]({urljoin(base,Q7_CASE_PATH)})\n"
  for link in heavy_case_links:
   intro+=f"- [{link['text']}]({urljoin(base,link['href'])})\n"
 intro+='\n[全ページ一覧]('+urljoin(base,'sitemap.html')+') · [製品比較]('+urljoin(base,'compare.html')+') · [分野別のよくある質問]('+urljoin(base,'faq.html')+') · [公開ページとMarkdownの索引]('+urljoin(base,'llms.txt')+') · [LLM向け全ページ本文]('+urljoin(base,'llms-full.txt')+')\n\n'
 intro+='## 販売企業・購入窓口\n\n'+sales['description']+'\n\n'+sales['body_camera_description']+'\n\n[株式会社INBYTEへ購入・導入を相談する]('+sales['contact_url']+')\n\n'
 intro+='[用途から選ぶ](content/uses.md) · [全製品](content/products.md) · [比較表](content/compare.md) · [販売パートナー募集](content/partners.md) · [出典](content/sources.md)\n\n'
 intro+='## 課題から製品を探す\n\n'+'\n'.join('- ['+home_use_labels[slug]+'](content/uses/'+slug+'.md)' for slug in priority_uses)+'\n\n'
 intro+='## よくある質問（Q&A）\n\n[分野別・用途別に質問を探す](content/faq.md)\n\n'+'\n'.join('- ['+F[fid]['question']+'](content/faq/'+F[fid]['category']+'.md#'+fid+')' for fid in ['faq-body-kyt','faq-body-ojt','faq-q-alarm','faq-q-kyt','faq-protect-camera','faq-add-10'])+'\n\n'
 intro+='## 全製品・機種の参照先\n\n'
 intro+='| 製品・機種 | 確認用の原稿 |\n| --- | --- |\n'
 for page in product_references:
  path=page['path']
  source='content/'+path.removesuffix('.html')+'.md'
  title=page['title'].replace('|','｜')
  label=f"[{title}]({urljoin(base,path)})" if base else title
  intro+=f"| {label} | [Markdown]({source}) |\n"
 intro+='\n'
 intro+='## 公開と更新\n\n[公開手順](PUBLISHING.md)に従ってGitHub Pagesを設定すると、HTML・正規URL・XMLサイトマップを公開URLに合わせて生成できます。編集元は `data/catalog.json` と `faq-content.json`、生成コマンドは `python build.py` です。FAQの回答・関連リンク・製品と用途の対応は同じデータからHTMLとMarkdownへ反映します。\n'
 (ROOT/'README.md').write_text(intro,encoding='utf-8')

class Audit(HTMLParser):
 def __init__(self):super().__init__();self.links=[];self.ids=set();self.h1=0;self.canonical=[];self.description=[];self.title='';self.in_title=False;self.in_json=False;self.raw='';self.schemas=[]
 def handle_starttag(self,tag,attrs):
  d=dict(attrs)
  if d.get('id'):self.ids.add(d['id'])
  if tag=='a' and 'href' in d:self.links.append(d['href'])
  if tag=='link' and d.get('rel')=='stylesheet':self.links.append(d['href'])
  if tag=='link' and d.get('rel')=='canonical':self.canonical.append(d['href'])
  if tag=='meta' and d.get('name')=='description':self.description.append(d['content'])
  if tag=='h1':self.h1+=1
  if tag=='title':self.in_title=True
  if tag=='script' and d.get('type')=='application/ld+json':self.in_json=True;self.raw=''
 def handle_endtag(self,tag):
  if tag=='title':self.in_title=False
  if tag=='script' and self.in_json:self.schemas.append(json.loads(self.raw));self.in_json=False
 def handle_data(self,d):
  if self.in_title:self.title+=d
  if self.in_json:self.raw+=d

def validate(out,base,production):
 parsed={}
 for page in pages:
  a=Audit();text=(out/page['path']).read_text(encoding='utf-8');a.feed(text);parsed[page['path']]=a
  assert a.h1==1,(page['path'],'h1')
  assert len(a.description)==1 and a.description[0],(page['path'],'description')
  if production:
   assert a.canonical==[urljoin(base,page['path'])],(page['path'],'canonical')
   assert a.schemas,(page['path'],'schema')
  assert 'noindex' not in text,(page['path'],'noindex')
 assert len({a.title for a in parsed.values()})==len(pages),'duplicate titles'
 graph={k:set() for k in parsed}
 for path,a in parsed.items():
  for href in a.links:
   u=urlparse(href)
   if u.scheme or u.netloc:continue
   target=posixpath.normpath(posixpath.join(posixpath.dirname(path),unquote(u.path))) if u.path else path
   assert (out/target).exists(),(path,href,'missing link')
   if u.fragment and target in parsed:assert u.fragment in parsed[target].ids,(path,href,'missing fragment')
   if target in parsed:graph[path].add(target)
 seen={'index.html'};queue=[('index.html',0)];depth={}
 while queue:
  current,n=queue.pop(0);depth[current]=n
  for nxt in graph[current]:
   if nxt not in seen:seen.add(nxt);queue.append((nxt,n+1))
 assert seen==set(parsed),'unreachable pages'
 for source in (ROOT/'content').rglob('*.md'):
  for link in re.findall(r'\]\(([^)]+)\)',source.read_text(encoding='utf-8')):
   if not urlparse(link).scheme:
    path_part,sep,fragment=link.partition('#');target=source.parent/unquote(path_part)
    assert target.exists(),(source,link)
    if sep:assert 'id="'+fragment+'"' in target.read_text(encoding='utf-8'),(source,link,'missing markdown fragment')
 if production:
  doc=ET.parse(out/'sitemap.xml');urls={e.text for e in doc.iter() if e.tag.endswith('loc')}
  assert urls=={urljoin(base,p['path']) for p in pages},'sitemap mismatch'
  text_urls = (out/'sitemap.txt').read_text(encoding='utf-8').splitlines()
  assert len(text_urls) == len(urls) and set(text_urls) == urls, 'text sitemap mismatch'
  assert 'Sitemap: '+urljoin(base,'sitemap.xml') in (out/'robots.txt').read_text(),'robots sitemap'
  llm_text=(out/'llms.txt').read_text(encoding='utf-8')
  assert 'Base URL: '+base in llm_text,'llms base url'
  assert urljoin(base,'llms-full.txt') in llm_text,'llms full link'
  for href in re.findall(r'\]\(([^)\s]+)\)',llm_text):
   if href.startswith(base):
    target_path=unquote(href[len(base):].split('#',1)[0])
    assert (out/target_path).exists(),('llms.txt',href,'missing target')
  assert 'User-agent: OAI-SearchBot' in (out/'robots.txt').read_text(encoding='utf-8'),'robots AI crawler'
  full_text=(out/'llms-full.txt').read_text(encoding='utf-8')
  for page in pages:
   assert '公開URL: '+urljoin(base,page['path'])+'\n' in full_text,(page['path'],'llms-full missing page')
  for href in re.findall(r'\]\(([^)\s]+)\)',full_text):
   assert urlparse(href).scheme or href.startswith('#'),(href,'llms-full relative link')
   if href.startswith(base):
    target_path=unquote(href[len(base):].split('#',1)[0])
    assert (out/target_path).exists(),('llms-full',href,'missing target')
  for page in pages:
   if page['product']:
    types=[node.get('@type') for schema_doc in parsed[page['path']].schemas for node in schema_doc.get('@graph',[])]
    assert 'Product' in types,(page['path'],'Product schema')
 report={'html_pages':len(pages),'product_pages':len(P),'use_pages':len(U),'comparisons':len(data['comparisons']),'internal_links':'PASS','markdown_links':'PASS','unique_titles':'PASS','one_h1':'PASS','all_pages_reachable':'PASS','max_click_depth':max(depth.values()),'canonical_and_sitemap':'PASS' if production else 'Generated during production build after URL is known','structured_data':'PASS' if production else 'Generated during production build after URL is known','llm_crawl_files':'PASS' if production else 'Generated during production build after URL is known','external_links':'Not checked by this offline validator','base_url':base}
 (ROOT/'validation-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--base-url',default=os.environ.get('SITE_BASE_URL') or config.get('base_url',''));ap.add_argument('--output',default='_site');ap.add_argument('--production',action='store_true');args=ap.parse_args()
 base=validate_base(args.base_url)
 if args.production and not base:ap.error('Production requires the actual --base-url / SITE_BASE_URL / site-config.json base_url')
 out=Path(args.output);out=out if out.is_absolute() else ROOT/out
 build(out,base,args.production);validate(out,base,args.production)
 if not base:print('Preview build: no fictitious canonical URLs or XML sitemap. GitHub Actions supplies the actual Pages URL.')
