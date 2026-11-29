# coffee-pot-ai

Coffee pot Computer Vision alarm

## OV7076 camera module.

This camera model can produce RGB565 and YUV422 image formats.
I'll research which of two methods potentially requre less resources for inference and can lead to a smaller models.
Here is the research that can be usefull in training with YUV422 format: `https://openaccess.thecvf.com/content_CVPRW_2020/papers/w26/Hickey_Hierarchical_Color_Learning_in_Convolutional_Neural_Networks_CVPRW_2020_paper.pdf`

In the follwing picture you can see wiring of camera:

![Alt text describing the image](doc/esp32-s3-wrrom-1-ov7670.drawio.svg)
