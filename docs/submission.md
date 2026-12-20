# Raat Rescue Ops · Team FrostByte

At 10:40 pm, a passer-by sees an elderly woman shivering near Nizamuddin station. A van picks her up. Then the shelter says it is full. Our prototype answers the next question. Where can the driver take her, and how will the person who reported it know she arrived?

We studied 23 nights of Delhi shelter records. In 24 of 74 observations of an over-capacity shelter, the closest other reporting shelter served a different listed purpose. That is why we check suitability and reported capacity before comparing road times.

A passer-by can report in Hindi or English. Amazon Transcribe handles Hindi voice notes. Amazon Bedrock extracts details, and Python rules rank cases. An S3 conditional write lets one van claim the case. When a caretaker declines, Lambda records the refusal and asks Amazon Location for routes from that shelter. The system excludes earlier refusals and shows the crew a new destination when available. AppSync prompts the screens to refresh. A human confirms arrival.

On 25 held-out recordings of staged situations, the intake system counted people correctly in 25 and matched all condition flags in 24. Landmark accuracy was weaker at 14 of 23 within 300 metres, so reporters can select a place or use GPS.

The cases are fictional. The prototype has no official dispatch integration. Crews confirm suitability and hold reported space for one hour within the demo. Actual shelter admission still needs a caretaker.

[Demo](https://youtu.be/8S9RHk5p8I8) · [App](https://main.dfj1qn8mebo0c.amplifyapp.com) · [Source, credits and evaluation](https://github.com/akshat333-debug/Raat-Rescue-Ops)

AI coding assistance included OpenAI Codex for review, fixes and tests.
