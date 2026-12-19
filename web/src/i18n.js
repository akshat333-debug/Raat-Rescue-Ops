// Words on the public screens (report + tracker), in English and Hindi. Staff screens stay English.
import { createContext, useContext } from 'react'

const en = {
  switchTo: 'हिंदी', title: 'Someone out in the cold tonight?',
  lede: 'Tell us who and where. A rescue van and a shelter bed are found for them, and you can watch it happen.',
  sos: 'Injured or unconscious?', sosCall: 'Call 112 first',
  who: 'Who needs help', whoPh: 'Budhe baba, kaanp rahe hain, kambal nahi hai', tapToAdd: 'Tap to add',
  quick: { elderly: 'elderly', child: 'child', woman: 'woman', shivering: 'shivering', 'no blanket': 'no blanket', sick: 'sick', injured: 'injured' },
  speak: 'Speak instead', again: 'Record again', stop: 'Stop', addPhoto: 'Add photo', changePhoto: 'Change photo', removePhoto: 'Remove photo',
  photoAsk: 'Photo only if the person agrees. Faces are blurred before anyone sees it.', blurred: 'Faces are blurred before anyone sees it.',
  photoNote: (t, ago) => [t.taken_at ? `Taken ${ago}` : 'No time tag', t.lat != null ? 'has a place tag' : 'no place tag',
    'tags removed before upload'].join(', '),
  where: 'Where', usingLandmark: 'Using the landmark you typed', usingGps: 'Using your location',
  gpsOff: 'Location is off: type a landmark', finding: 'Finding your location…', landmarkPh: 'Or type the nearest landmark, e.g. AIIMS gate 2',
  landmarkLabel: 'Nearest landmark', which: 'Which one? Tap it to send', notListed: 'Not listed? Add the area to the landmark above.',
  noPlace: 'No place by that name in Delhi. Add the area, e.g. "Jama Masjid, Chandni Chowk".',
  send: 'Send report', sending: 'Sending…', findingPlace: 'Finding the place…',
  coldLow: 'lowest in Delhi in the next 12 hours', beds: (n) => `empty beds in ${n} night shelters`,
  source: (d) => `DUSIB count of ${d}. Forecast: Open-Meteo.`,
  checking: 'Checking where your report is…', safe: 'Safe tonight', closed: 'Report closed', onIt: 'Help is on it',
  steps: ['Report received', 'Van assigned', 'Van on the way', 'Picked up', 'Safe in a shelter'],
  stepText: ['Van teams can see it now. Waiting for a van.', 'A van has taken it.', 'A van is on the way.',
    (s) => `Heading to ${s || 'a shelter'}.`, (s) => `Safe inside ${s || 'a shelter'} tonight. Thank you for reporting.`],
  side: {
    denied_at_shelter: 'The shelter was full. The control room is finding another one.',
    refused: 'The person chose not to come. The van left a blanket if they wanted one.',
    recheck_scheduled: 'The person chose not to come. A van will check again in 2 hours.',
    duplicate: 'Someone else reported the same people. That report is being handled.',
    cancelled: 'This report is closed. Thank you for looking out.',
  },
  live: 'Live: this page updates by itself.', stayNear: 'Stay nearby only if it is safe. If the person is injured or unconscious, call',
  waitTips: 'While you wait: if they agree, help them out of the wind and keep them talking. Do not give alcohol.',
  another: 'Report someone else', withdraw: 'They left or got help',
  withdrawWhy: 'What happened?', withdrawReasons: { left: 'They moved away', helped: 'Someone else helped them', mistake: 'I reported by mistake' },
  withdrawDo: 'Close my report', back: 'Back', mine: 'Your reports', locale: 'en-IN',
}

const hi = {
  switchTo: 'English', title: 'आज रात कोई ठंड में बाहर है?',
  lede: 'बताइए कौन है और कहाँ। उनके लिए रेस्क्यू वैन और शेल्टर में बिस्तर ढूँढा जाता है, और आप यहीं देख सकते हैं।',
  sos: 'चोट लगी है या बेहोश हैं?', sosCall: 'पहले 112 पर कॉल करें',
  who: 'किसे मदद चाहिए', whoPh: 'बूढ़े बाबा, काँप रहे हैं, कंबल नहीं है', tapToAdd: 'छूकर जोड़ें',
  quick: { elderly: 'बुज़ुर्ग', child: 'बच्चा', woman: 'महिला', shivering: 'काँप रहे हैं', 'no blanket': 'कंबल नहीं', sick: 'बीमार', injured: 'चोट' },
  speak: 'बोलकर बताएँ', again: 'फिर से रिकॉर्ड करें', stop: 'रोकें', addPhoto: 'फ़ोटो जोड़ें', changePhoto: 'फ़ोटो बदलें', removePhoto: 'फ़ोटो हटाएँ',
  photoAsk: 'फ़ोटो तभी लें जब व्यक्ति राज़ी हो। किसी के देखने से पहले चेहरे धुंधले कर दिए जाते हैं।',
  blurred: 'किसी के देखने से पहले चेहरे धुंधले कर दिए जाते हैं।',
  photoNote: (t, ago) => [t.taken_at ? `${ago} ली गई` : 'समय दर्ज नहीं', t.lat != null ? 'जगह दर्ज है' : 'जगह दर्ज नहीं',
    'भेजने से पहले ये जानकारी हटा दी जाती है'].join(', '),
  where: 'कहाँ', usingLandmark: 'आपकी लिखी जगह से', usingGps: 'आपकी लोकेशन से',
  gpsOff: 'लोकेशन बंद है: पास की जगह का नाम लिखें', finding: 'लोकेशन ढूँढ रहे हैं…', landmarkPh: 'या पास की जगह लिखें, जैसे AIIMS गेट 2',
  landmarkLabel: 'पास की जगह', which: 'कौन-सी? छूकर भेजें', notListed: 'सूची में नहीं? ऊपर इलाके का नाम भी जोड़ें।',
  noPlace: 'दिल्ली में इस नाम की जगह नहीं मिली। इलाका जोड़ें, जैसे "जामा मस्जिद, चाँदनी चौक"।',
  send: 'रिपोर्ट भेजें', sending: 'भेज रहे हैं…', findingPlace: 'जगह ढूँढ रहे हैं…',
  coldLow: 'अगले 12 घंटों में दिल्ली का सबसे कम तापमान', beds: (n) => `${n} रैन बसेरों में खाली बिस्तर`,
  source: (d) => `DUSIB की ${d} की गिनती। मौसम: Open-Meteo।`,
  checking: 'आपकी रिपोर्ट की स्थिति देख रहे हैं…', safe: 'आज रात सुरक्षित', closed: 'रिपोर्ट बंद', onIt: 'मदद पहुँच रही है',
  steps: ['रिपोर्ट मिली', 'वैन तय हुई', 'वैन रास्ते में है', 'वैन में बैठा लिया', 'शेल्टर में सुरक्षित'],
  stepText: ['वैन टीमें इसे देख रही हैं। वैन का इंतज़ार है।', 'एक वैन ने इसे ले लिया है।', 'वैन रास्ते में है।',
    (s) => `${s || 'शेल्टर'} ले जा रहे हैं।`, (s) => `आज रात ${s || 'शेल्टर'} में सुरक्षित। रिपोर्ट करने के लिए धन्यवाद।`],
  side: {
    denied_at_shelter: 'शेल्टर भरा था। कंट्रोल रूम दूसरा ढूँढ रहा है।',
    refused: 'व्यक्ति आने को तैयार नहीं थे। वैन ने कंबल दिया, अगर उन्होंने लिया।',
    recheck_scheduled: 'व्यक्ति आने को तैयार नहीं थे। 2 घंटे बाद वैन फिर देखेगी।',
    duplicate: 'किसी और ने इन्हीं लोगों की रिपोर्ट की है। उस पर काम हो रहा है।',
    cancelled: 'यह रिपोर्ट बंद हो गई। ध्यान रखने के लिए धन्यवाद।',
  },
  live: 'लाइव: यह पेज अपने आप बदलता है।', stayNear: 'सुरक्षित हो तभी पास रुकें। चोट लगी हो या बेहोश हों तो कॉल करें',
  waitTips: 'इंतज़ार में: अगर वे राज़ी हों तो हवा से बचाएँ और बात करते रहें। शराब न दें।',
  another: 'किसी और की रिपोर्ट करें', withdraw: 'वे चले गए या मदद मिल गई',
  withdrawWhy: 'क्या हुआ?', withdrawReasons: { left: 'वे कहीं और चले गए', helped: 'किसी और ने मदद कर दी', mistake: 'गलती से रिपोर्ट हुई' },
  withdrawDo: 'मेरी रिपोर्ट बंद करें', back: 'वापस', mine: 'आपकी रिपोर्टें', locale: 'hi-IN',
}

export const STR = { en, hi }
export const Lang = createContext(en)
export const useT = () => useContext(Lang)
export const initialLang = () => localStorage.getItem('rro-lang') || (navigator.language?.startsWith('hi') ? 'hi' : 'en')
