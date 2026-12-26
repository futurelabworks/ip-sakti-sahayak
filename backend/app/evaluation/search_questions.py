"""Search test set: how people ask, in English and Hindi, and the rule that should be found.

The questions avoid copying the wording of the law files, because users don't know it.
"""

ABS, BD, BR = "ABS Regulations 2025", "Biological Diversity Act 2002", "Biological Diversity Rules 2024"
PA, PR = "Patents Act 1970", "Patents Rules 2003 (amended 2024)"
AD, DR = "Drugs and Magic Remedies Act 1954", "Drugs Rules 1945"
FA, PH = "FSSAI Ayurveda Aahara 2022", "CDSCO Phytopharmaceutical Guidelines 2015"
WT, US = "WIPO GRATK Treaty 2024", "US FDA Botanical Guidance 2016"

# (jurisdiction, English, Hindi, expected rule)
QUESTIONS = [
    ("IN", "Can I own rights over a churna recipe from an old Ayurvedic book?", "क्या मैं पुरानी आयुर्वेदिक किताब के चूर्ण के नुस्खे पर पेटेंट ले सकता हूँ?", f"{PA}, Section 3(p)"),
    ("IN", "I just blended five common herbs together. Is that an invention?", "मैंने पाँच आम जड़ी-बूटियाँ मिला दी हैं। क्या यह आविष्कार माना जाएगा?", f"{PA}, Section 3(e)"),
    ("IN", "I made a slightly different version of a known plant compound. What must I prove?", "मैंने एक ज्ञात पौधे के यौगिक का थोड़ा अलग रूप बनाया है। मुझे क्या साबित करना होगा?", f"{PA}, Section 3(d)"),
    ("IN", "Can a new Panchakarma procedure for patients be patented?", "क्या मरीजों के लिए नई पंचकर्म विधि का पेटेंट हो सकता है?", f"{PA}, Section 3(i)"),
    ("IN", "What makes something count as an invention at all?", "किसी चीज़ को आविष्कार कब माना जाता है?", f"{PA}, Section 2(1)(j)"),
    ("IN", "We are a small startup. How do we get our application checked sooner?", "हम एक छोटा स्टार्टअप हैं। हमारे आवेदन की जाँच जल्दी कैसे होगी?", f"{PR}, Form 18A"),
    ("IN", "After I get the patent, how often must I report that I am using it?", "पेटेंट मिलने के बाद उसके उपयोग की जानकारी कितनी बार देनी होती है?", f"{PR}, Rule 131"),
    ("IN", "I am Indian. What do I submit to the biodiversity authority before my patent is granted?", "मैं भारतीय हूँ। पेटेंट मिलने से पहले जैव विविधता प्राधिकरण को कौन सा फॉर्म देना होगा?", f"{BR}, Form 8"),
    ("IN", "Our parent company is in Germany. Which biodiversity form is for us?", "हमारी मूल कंपनी जर्मनी में है। हमारे लिए जैव विविधता का कौन सा फॉर्म है?", f"{BR}, Form 7"),
    ("IN", "My patent is ready and I now want to start selling. Which approval is next?", "मेरा पेटेंट तैयार है और अब मैं बेचना चाहता हूँ। अब कौन सी मंज़ूरी चाहिए?", f"{BR}, Form 9"),
    ("IN", "Do I have to tell the state board before collecting plants for business?", "व्यापार के लिए पौधे इकट्ठा करने से पहले क्या राज्य बोर्ड को बताना होगा?", f"{BD}, Section 7"),
    ("IN", "How large is the fine if I ignore the biodiversity law?", "जैव विविधता कानून न मानने पर कितना जुर्माना लगता है?", f"{BD}, Section 55"),
    ("IN", "How much of my sales do I share if I earn 20 crore a year?", "अगर मेरी सालाना कमाई 20 करोड़ है तो बिक्री का कितना हिस्सा देना होगा?", f"{ABS}, Commercial use"),
    ("IN", "We buy ashwagandha from farmers who grow it. Do we still pay a share?", "हम अश्वगंधा उगाने वाले किसानों से खरीदते हैं। क्या फिर भी हिस्सा देना होगा?", f"{ABS}, Cultivated medicinal plants"),
    ("IN", "Can my poster say the tablet removes sugar disease?", "क्या मैं पोस्टर पर लिख सकता हूँ कि गोली शुगर की बीमारी ठीक करती है?", f"{AD}, Section 3"),
    ("IN", "Could I go to jail for a false medicine advertisement?", "क्या दवा के गलत विज्ञापन के लिए जेल हो सकती है?", f"{AD}, Penalties"),
    ("IN", "Must the government clear my Ayurvedic ad before it runs?", "क्या आयुर्वेदिक विज्ञापन चलाने से पहले सरकार की अनुमति लेनी होगी?", f"{DR}, Rule 170"),
    ("IN", "What proof do I need to get a licence for my own herbal medicine?", "अपनी हर्बल दवा का लाइसेंस लेने के लिए मुझे क्या प्रमाण देना होगा?", f"{DR}, Rule 158B"),
    ("IN", "Can I add vitamin C to an Ayurvedic health food?", "क्या मैं आयुर्वेदिक खाद्य पदार्थ में विटामिन सी मिला सकता हूँ?", f"{FA}, Critical Formulation Constraints"),
    ("IN", "How many marker compounds must a purified plant drug have?", "शुद्ध किए गए पौधे की दवा में कितने मार्कर यौगिक होने चाहिए?", f"{PH}, Definition (Rule 2(eb))"),
    ("INT", "Is the new world treaty on plant knowledge already binding?", "क्या पौधों के ज्ञान पर नई अंतरराष्ट्रीय संधि लागू हो चुकी है?", f"{WT}, Entry into force"),
    ("INT", "Will I have to say which country my herb came from?", "क्या मुझे बताना होगा कि मेरी जड़ी-बूटी किस देश से आई है?", f"{WT}, Article 3"),
    ("INT", "Could I lose my patent abroad for not revealing the plant source?", "क्या पौधे का स्रोत न बताने पर विदेश में मेरा पेटेंट रद्द हो सकता है?", f"{WT}, Article 5"),
    ("INT", "How can I sell my herbal capsules in America?", "मैं अमेरिका में अपने हर्बल कैप्सूल कैसे बेच सकता हूँ?", f"{US}, Dual Regulatory Pathways for Ayurvedic Formulations in the US"),
    ("INT", "I collected plants in Nepal. Do I need that country's permission?", "मैंने नेपाल में पौधे इकट्ठा किए। क्या उस देश की अनुमति चाहिए?", "Nagoya Protocol, Prior informed consent and agreed terms"),
]
