                                                                              
                                                                               
                                                                              
import pya
ly = pya.Layout()
ly.read(src)
ly.cell("sky130_fd_sc_hd__tapvpwrvgnd_1").shapes(ly.layer(236, 0)).insert(pya.Box(0, 0, 460, 2720))
ly.write(dst)
