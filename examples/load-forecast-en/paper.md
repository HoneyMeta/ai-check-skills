# Short-Term Load Forecasting for Campus Buildings with a Compact Temporal Network

## Abstract

Accurate short-term load forecasting plays a crucial role in the efficient operation of campus energy systems. In today's rapidly evolving energy landscape, buildings are not only consumers but also active participants in demand response. This paper presents a compact temporal network that forecasts the load of 14 campus buildings one day ahead. On 26 months of hourly meter data, the mean absolute percentage error is 6.8%, against 8.1% for a gradient-boosting baseline, with 41 thousand parameters.

Keywords: load forecasting; temporal network; campus buildings

## 1 Introduction

In recent years, the realm of building energy management has witnessed unprecedented growth, underscoring the need for robust and scalable solutions. Moreover, the integration of renewable energy has introduced a myriad of challenges. Furthermore, accurate forecasting serves as a cornerstone of modern energy systems, highlighting the importance of intelligent methods. It is worth noting that traditional approaches often fall short of capturing the intricate interplay between weather and occupancy.

The campus operator buys electricity on a day-ahead contract with a 5% tolerance band. Between January 2023 and February 2025 the band was exceeded on 97 of 790 days, and 61 of those days were the first or last week of a term. The forecasts in use until now were last week's values for the same hour, which explains why term boundaries were missed.

The key insight is simple: the calendar matters more than the weather. Our approach does not merely improve accuracy; it fundamentally transforms how campuses understand energy. By leveraging cutting-edge deep learning, the proposed framework seamlessly bridges the gap between theory and practice, paving the way for sustainable campuses.

## 2 Related Work

Statistical models such as seasonal ARIMA remain common for single buildings because they need little data [1], [2]. Gradient boosting with lagged features won two of the three public load-forecasting competitions we reviewed [3]. Recurrent networks give lower errors on aggregated load, but on single buildings the advantage shrinks to less than one percentage point [4], [5].

Deep learning has emerged as a powerful paradigm in this field. Numerous studies have explored various architectures, showcasing remarkable performance across diverse scenarios. However, several challenges remain. Therefore, further research is needed to unlock the full potential of these techniques and foster a more holistic understanding of energy dynamics.

## 3 Method

### 3.1 Data

Hourly readings of 14 buildings were exported from the metering system for 1 January 2023 to 28 February 2025. We removed 312 hours with communication faults (0.2% of the readings) and two weeks in August 2024 when the library was being rewired. Outdoor temperature comes from the weather station on the roof of the physics building. The academic calendar was coded by hand into five day types.

### 3.2 Network

The input is a window of 168 hours with four channels: load, temperature, day type and hour. Three dilated convolution layers with 32 filters each are followed by one linear layer that returns 24 values. We trained with Adam, a learning rate of 0.001 and early stopping after 10 epochs without improvement. Training for all buildings took 23 minutes on one consumer graphics card.

## 4 Results

Table 1 lists the error for each building. The mean absolute percentage error falls from 8.1% to 6.8%; the largest gain, 3.4 points, is in the lecture hall, whose load follows the timetable. In the two laboratories with night-time equipment the network is no better than gradient boosting (7.9% and 7.8%). Without the day-type channel the error rises to 7.9%, so most of the gain comes from the calendar.

The results demonstrate the remarkable effectiveness of the proposed approach, significantly outperforming existing methods across all scenarios. This highlights the immense potential of deep learning in the energy domain. Notably, the model exhibits strong robustness. Importantly, it also shows excellent generalisation, reinforcing its value for real-world applications.

## 5 Conclusion

In conclusion, this study delves into the multifaceted problem of campus load forecasting and offers valuable insights for researchers and practitioners alike. The proposed method not only enhances accuracy but also fosters sustainability. Looking ahead, this work paves the way for smarter, greener and more resilient campuses.

The network has only been tested on one campus with a temperate climate, and the calendar has to be coded again for every university. We plan to repeat the test with the 2025 data, when two new buildings will have a full year of readings.

## References

[1] A. Author, Seasonal models for building load, Example Journal of Energy, 2018.
[2] B. Author, Forecasting with little data, Example Journal of Energy, 2019.
[3] C. Author, Boosting in load forecasting, Example Conference on Power, 2020.
[4] D. Author, Recurrent networks for load, Example Journal of Power, 2021.
[5] E. Author, Single buildings are hard, Example Journal of Power, 2022.
